"""In-house Meta Instagram Webhook Router for Comment-to-DM Automation.

Handles:
- Meta Hub Challenge verification (GET)
- Signature validation & comment event extraction (POST)
- Any-comment & keyword-based triggers
- Deduplication via SQLite interactions log
- Dispatching Meta Graph API Private Replies (DM) with cheat sheet links
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
import requests

webhook_router = APIRouter(prefix="/api/webhooks/instagram", tags=["Instagram Webhook"])

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
DB_PATH = BASE_DIR / "queue.db"

VERIFY_TOKEN = os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "remotion_instagram_verify_token").strip()
APP_SECRET = os.getenv("INSTAGRAM_APP_SECRET", "").strip()
ACCESS_TOKEN = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
DEFAULT_DOMAIN = (
    os.getenv("PUBLIC_DASHBOARD_URL", "").rstrip("/")
    or os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    or "https://remotion-render-engine-1.onrender.com"
)


def init_interactions_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS instagram_interactions (
                comment_id TEXT PRIMARY KEY,
                user_id TEXT,
                username TEXT,
                media_id TEXT,
                comment_text TEXT,
                status TEXT DEFAULT 'pending',
                reply_message TEXT,
                created_at TEXT
            )
            """
        )
        conn.commit()


init_interactions_db()


def verify_meta_signature(payload: bytes, signature_header: str | None) -> bool:
    """Verifies SHA-256 HMAC signature from Meta webhook."""
    if not APP_SECRET or not signature_header:
        # If no APP_SECRET is configured, accept the payload in development mode
        return True

    expected_prefix = "sha256="
    if not signature_header.startswith(expected_prefix):
        return False

    received_sig = signature_header[len(expected_prefix):]
    computed_sig = hmac.new(
        APP_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(received_sig, computed_sig)


def get_latest_cheat_sheet_slug() -> str:
    """Finds the most recently generated cheat sheet slug."""
    sheets_dir = PROJECT_DIR / "data" / "cheat_sheets"
    if sheets_dir.is_dir():
        json_files = sorted(sheets_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if json_files:
            try:
                data = json.loads(json_files[0].read_text(encoding="utf-8"))
                return data.get("slug", json_files[0].stem)
            except Exception:
                pass
    return "engineering-cheat-sheet"


def extract_quiz_pick(comment_text: str) -> str | None:
    """Extract an A/B/C quiz pick from a short comment without false-matching 'a' in prose."""
    text = (comment_text or "").strip()
    if not text:
        return None
    m = re.match(
        r"^(?:option\s+|ans(?:wer)?\s*[:\-]?\s*)?([abc])\s*[!.)]*$",
        text,
        flags=re.IGNORECASE,
    )
    if m:
        return m.group(1).upper()
    m2 = re.search(r"\b(?:option|answer)\s*[:\-]?\s*([ABC])\b", text, flags=re.IGNORECASE)
    if m2:
        return m2.group(1).upper()
    return None


def send_private_reply_dm(
    comment_id: str,
    message_text: str,
    access_token: str | None = None,
) -> dict[str, Any]:
    """Dispatches a Private Reply DM to a commenter via Meta Graph API if enabled.
    
    By default, Meta Business Suite handles Comment-to-Message natively.
    """
    if os.getenv("ENABLE_DEVELOPER_DM", "false").lower() not in ("true", "1"):
        print(f"[Instagram Webhook] Comment {comment_id} logged. DM handled natively by Meta Business Suite.", flush=True)
        return {
            "status": "meta_business_suite",
            "message": "DM handled natively by Meta Business Suite.",
            "comment_id": comment_id,
        }

    token = access_token or os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip() or ACCESS_TOKEN or os.getenv("INSTAGRAM_PAGE_ACCESS_TOKEN", "").strip()
    if not token:
        # Mock/development mode when access token is not set
        print(f"[Instagram Webhook] [MOCK] No INSTAGRAM_ACCESS_TOKEN configured in environment. Recorded in interaction log for comment_id={comment_id}", flush=True)
        return {
            "status": "mocked",
            "message": "Token not configured; DM recorded in local interaction log.",
            "comment_id": comment_id,
        }

    target = os.getenv("INSTAGRAM_PAGE_ID", "").strip() or os.getenv("INSTAGRAM_ACCOUNT_ID", "").strip() or "me"
    endpoint = f"https://graph.facebook.com/v20.0/{target}/messages"
    payload = {
        "recipient": {
            "comment_id": comment_id,
        },
        "message": {
            "text": message_text,
        },
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    print(f"[Instagram Webhook] Dispatching Private Reply DM for comment {comment_id} via {endpoint}...", flush=True)
    try:
        res = requests.post(endpoint, json=payload, headers=headers, timeout=10)
        print(f"[Instagram Webhook] Meta Graph API returned HTTP {res.status_code}: {res.text}", flush=True)
        try:
            data = res.json()
        except Exception:
            data = {"raw": res.text}

        if res.ok:
            return {"status": "sent", "response": data}

        # Fallback attempt if /me/messages format had issues
        alt_endpoint = f"https://graph.facebook.com/v20.0/{comment_id}/messages"
        print(f"[Instagram Webhook] Retrying with alternative endpoint {alt_endpoint}...", flush=True)
        alt_res = requests.post(alt_endpoint, json={"message": message_text}, headers=headers, timeout=10)
        print(f"[Instagram Webhook] Alternative Meta API returned HTTP {alt_res.status_code}: {alt_res.text}", flush=True)
        try:
            alt_data = alt_res.json()
        except Exception:
            alt_data = {"raw": alt_res.text}

        if alt_res.ok:
            return {"status": "sent", "response": alt_data}

        return {"status": "failed", "error": data, "alt_error": alt_data}
    except Exception as err:
        print(f"[Instagram Webhook] Exception during Private Reply dispatch: {err}", flush=True)
        return {"status": "error", "error": str(err)}


@webhook_router.get("", response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
) -> PlainTextResponse:
    """Meta Webhook Challenge verification handshake."""
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Verification token mismatch")


@webhook_router.post("")
async def receive_webhook_event(
    request: Request,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
) -> dict[str, Any]:
    """Processes incoming Instagram Webhook events (e.g. comments)."""
    raw_body = await request.body()
    if not verify_meta_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        data = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    processed_events = []
    slug = get_latest_cheat_sheet_slug()
    base_url = DEFAULT_DOMAIN or "https://remotion-render-engine-1.onrender.com"
    doc_url = f"{base_url}/api/cheat-sheets/{slug}"

    now_iso = datetime.now(timezone.utc).isoformat()

    # Meta Webhook format: data.entry[].changes[].value
    entries = data.get("entry", [])
    print(f"[Instagram Webhook] Incoming webhook: {len(entries)} entry/entries", flush=True)
    for entry in entries:
        changes = entry.get("changes", [])
        for change in changes:
            field = change.get("field")
            if field != "comments":
                continue

            value = change.get("value", {})
            comment_id = value.get("id")
            if not comment_id:
                continue

            comment_text = value.get("text", "")
            user_info = value.get("from", {})
            user_id = user_info.get("id")
            username = user_info.get("username", "developer")
            media_id = value.get("media", {}).get("id")

            print(f"[Instagram Webhook] Processing comment: ID={comment_id}, User=@{username}, Media={media_id}, Text={comment_text!r}", flush=True)

            # Check deduplication
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute("SELECT comment_id FROM instagram_interactions WHERE comment_id = ?", (comment_id,))
                if cur.fetchone():
                    print(f"[Instagram Webhook] Comment {comment_id} already processed, skipping duplicate.", flush=True)
                    continue

            # Build reply message
            quiz_pick = extract_quiz_pick(comment_text)
            target_url = f"{doc_url}?pick={quiz_pick}#quiz" if quiz_pick else doc_url
            if quiz_pick:
                reply_text = (
                    f"Hey @{username}! 👋 Nice guess (Option {quiz_pick})!\n\n"
                    f"🎯 Check if you nailed it + grab the full cheat sheet here:\n"
                    f"{target_url}\n\n"
                    f"💡 Tip: Follow our profile so future guides and quizzes land straight in your primary inbox! 🚀"
                )
            else:
                reply_text = (
                    f"Hey @{username}! 👋 Thanks for checking out our architecture breakdown.\n\n"
                    f"📄 Here is your technical cheat sheet & reference guide:\n"
                    f"{target_url}\n\n"
                    f"💡 Tip: Follow our profile so future guides and technical breakdowns land straight in your primary inbox! 🚀"
                )

            # Dispatch DM
            dm_res = send_private_reply_dm(comment_id, reply_text)
            print(f"[Instagram Webhook] Result for comment {comment_id}: status={dm_res.get('status')}", flush=True)

            # Record interaction
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO instagram_interactions (
                        comment_id, user_id, username, media_id, comment_text, status, reply_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        comment_id,
                        user_id,
                        username,
                        media_id,
                        comment_text,
                        dm_res.get("status", "processed"),
                        reply_text,
                        now_iso,
                    ),
                )
                conn.commit()

            processed_events.append({
                "comment_id": comment_id,
                "username": username,
                "status": dm_res.get("status"),
            })

    return {"status": "ok", "processed": len(processed_events), "events": processed_events}


@webhook_router.get("/interactions")
def list_interactions(limit: int = 20) -> list[dict[str, Any]]:
    """Returns the recent automated DM interactions log."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM instagram_interactions ORDER BY created_at DESC LIMIT ?", (limit,))
        return [dict(row) for row in cur.fetchall()]
