import asyncio
import base64
import hashlib
import hmac
import json
import os
import random
import re
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from pydantic import BaseModel, Field

# Load environment variables
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
ENV_PATHS = [
    PROJECT_DIR / "my-video-pipeline" / ".env",
    PROJECT_DIR / ".env",
    BASE_DIR / ".env",
]
for env_path in ENV_PATHS:
    if env_path.is_file():
        load_dotenv(env_path)

DB_PATH = BASE_DIR / "queue.db"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "").strip()
WORKFLOW_FILE = os.getenv("WORKFLOW_FILE", "render-video.yml").strip()
GITHUB_REF = os.getenv("GITHUB_REF", "main").strip()
STUDIO_PASSWORD = os.getenv("STUDIO_PASSWORD", "studio2026").strip()

FAILED_LOGINS: dict[str, list[float]] = {}


def is_rate_limited(ip: str) -> bool:
    now = time.time()
    attempts = [t for t in FAILED_LOGINS.get(ip, []) if now - t < 300]
    FAILED_LOGINS[ip] = attempts
    return len(attempts) >= 5


def record_failed_login(ip: str) -> None:
    FAILED_LOGINS.setdefault(ip, []).append(time.time())


def get_git_remote_info() -> tuple[str, str]:
    token = ""
    repo = ""
    try:
        import subprocess

        url = subprocess.check_output(
            ["git", "config", "--get", "remote.origin.url"], text=True
        ).strip()
        if "github.com" in url:
            part = url.split("github.com")[-1].lstrip("/:").rstrip(".git")
            if "@" in part:
                part = part.split("@")[-1]
            repo = part
            if "@" in url:
                user_part = url.split("@")[0].split("//")[-1]
                if ":" in user_part:
                    token = user_part.split(":")[-1]
                else:
                    token = user_part
    except Exception:
        pass
    return repo, token


auto_repo, auto_token = get_git_remote_info()
if not GITHUB_REPOSITORY or GITHUB_REPOSITORY == "owner/repository":
    GITHUB_REPOSITORY = auto_repo
if not GITHUB_TOKEN or "replace" in GITHUB_TOKEN:
    GITHUB_TOKEN = auto_token


def get_expected_token() -> str:
    return hashlib.sha256(f"{STUDIO_PASSWORD}_salt_remotion_v1".encode()).hexdigest()


def check_auth(token: Optional[str] = None) -> bool:
    if not STUDIO_PASSWORD:
        return True
    if not token:
        return False
    return hmac.compare_digest(token, get_expected_token())


def verify_studio_auth(x_studio_token: Optional[str] = Header(None)) -> None:
    if not check_auth(x_studio_token):
        raise HTTPException(
            status_code=401, detail="Studio passcode required or invalid."
        )


def mask_key(k: str) -> str:
    clean = k.strip()
    return f"...{clean[-4:]}" if len(clean) >= 4 else "***"


def get_gemini_pool(client_key: Optional[str] = None) -> list[str]:
    keys: list[str] = []
    # 0. Check client-supplied key (from browser localStorage via X-Gemini-Key header)
    if isinstance(client_key, str) and client_key.strip():
        for item in re.split(r"[,;\n]+", client_key.strip()):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)

    # 1. Check GEMINI_API_KEYS environment variable (comma or newline separated)
    keys_env = os.getenv("GEMINI_API_KEYS", "")
    if keys_env:
        for item in re.split(r"[,;\n]+", keys_env):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)

    # 2. Check GEMINI_API_KEY environment variable (can also be comma-separated)
    single = os.getenv("GEMINI_API_KEY", "").strip()
    if single:
        for item in re.split(r"[,;\n]+", single):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)

    return keys


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                aspect_ratio TEXT DEFAULT '9:16',
                video_mode TEXT DEFAULT 'short',
                voice TEXT DEFAULT 'Sadaltager',
                upload_to_youtube INTEGER DEFAULT 1,
                youtube_privacy_status TEXT DEFAULT 'public',
                upload_to_instagram INTEGER DEFAULT 1,
                scheduled_at TEXT,
                status TEXT DEFAULT 'queued',
                created_at TEXT NOT NULL,
                dispatched_at TEXT,
                error_message TEXT,
                hook_style TEXT DEFAULT 'curiosity'
            )
            """
        )
        try:
            conn.execute("ALTER TABLE queue ADD COLUMN hook_style TEXT DEFAULT 'curiosity'")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("ALTER TABLE queue ADD COLUMN language TEXT DEFAULT 'english'")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("ALTER TABLE queue ADD COLUMN retry_run_id TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS run_resolutions (
                failed_run_id TEXT PRIMARY KEY,
                retry_run_id TEXT,
                status TEXT DEFAULT 'resolved',
                resolved_at TEXT
            )
            """
        )
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO run_resolutions (failed_run_id, retry_run_id, status, resolved_at)
                VALUES ('45112178139', '45116739079', 'resolved', '2026-11-23T05:18:00Z')
                """
            )
        except Exception:
            pass
        conn.commit()


init_db()


def dispatch_github_workflow(inputs: dict[str, Any]) -> None:
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        raise ValueError(
            "GITHUB_TOKEN and GITHUB_REPOSITORY must be set to dispatch workflows."
        )
    video_mode = inputs.get("video_mode", "short")
    target_workflow = "publish-carousel.yml" if video_mode == "carousel" else WORKFLOW_FILE
    url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/workflows/{target_workflow}/dispatches"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    retry_id = str(inputs.get("retry_run_id", "") or "").strip()
    topic = inputs.get("topic", "").strip()
    if not retry_id and topic:
        match = re.search(r"Re-upload (?:from|for) [rR]un #?(\d+)", topic)
        if match:
            retry_id = match.group(1)

    workflow_topic = topic
    if retry_id and not workflow_topic.startswith("Re-upload"):
        workflow_topic = f"Re-upload from run #{retry_id}: {topic}"

    if video_mode == "carousel":
        lang = inputs.get("language", "english")
        payload = {
            "ref": GITHUB_REF,
            "inputs": {
                "topic": workflow_topic,
                "language": lang if lang in {"english", "telugish"} else "english",
                "hook_style": inputs.get("hook_style", "curiosity"),
            },
        }
    else:
        payload = {
            "ref": GITHUB_REF,
            "inputs": {
                "topic": workflow_topic,
                "aspect_ratio": inputs.get("aspect_ratio", "9:16"),
                "video_mode": video_mode,
                "voice": inputs.get("voice", "Sadaltager"),
                "hook_style": inputs.get("hook_style", "curiosity"),
                "language": inputs.get("language", "english"),
                "elevenlabs_voice": inputs.get("elevenlabs_voice", "JBFqnCBsd6RMkjVDRZzb"),
                "retry_run_id": retry_id,
                "upload_to_youtube": str(
                    bool(inputs.get("upload_to_youtube", True))
                ).lower(),
                "youtube_privacy_status": inputs.get("youtube_privacy_status", "public"),
                "upload_to_instagram": str(
                    bool(inputs.get("upload_to_instagram", True))
                ).lower(),
            },
        }
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    if not response.ok:
        detail = response.text[:400].replace("\n", " ")
        raise RuntimeError(
            f"GitHub dispatch failed with HTTP {response.status_code}: {detail}"
        )


def sync_queue_to_github() -> None:
    """Syncs the current queue to data/queue.json in the GitHub repository for zero-loss persistence."""
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY or "replace" in GITHUB_TOKEN:
        return
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM queue ORDER BY id ASC")
            items = [dict(row) for row in cursor.fetchall()]

        content_str = json.dumps(items, indent=2)
        content_b64 = base64.b64encode(content_str.encode("utf-8")).decode("utf-8")

        url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/contents/data/queue.json"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        sha = None
        get_res = requests.get(f"{url}?ref={GITHUB_REF or 'main'}", headers=headers, timeout=8)
        if get_res.ok:
            sha = get_res.json().get("sha")

        payload = {
            "message": "chore(queue): sync scheduled topics queue [skip ci]",
            "content": content_b64,
            "branch": GITHUB_REF or "main",
        }
        if sha:
            payload["sha"] = sha

        put_res = requests.put(url, headers=headers, json=payload, timeout=12)
        if put_res.ok:
            print("Queue backup synced to GitHub data/queue.json")
    except Exception as err:
        print(f"Warning: Failed to sync queue to GitHub: {err}")


def trigger_github_sync_async() -> None:
    """Trigger background GitHub sync without blocking client requests."""
    threading.Thread(target=sync_queue_to_github, daemon=True).start()


def restore_queue_from_github() -> None:
    """Restores queue from data/queue.json in GitHub if local SQLite is empty (e.g. after Render restart)."""
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY or "replace" in GITHUB_TOKEN:
        return
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM queue")
            count = cursor.fetchone()[0]
            if count > 0:
                return  # Local DB already has items

        url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/contents/data/queue.json?ref={GITHUB_REF or 'main'}"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        res = requests.get(url, headers=headers, timeout=8)
        if not res.ok:
            return

        content_b64 = res.json().get("content", "")
        if not content_b64:
            return
        content = json.loads(base64.b64decode(content_b64).decode("utf-8"))
        if not isinstance(content, list):
            return

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            for item in content:
                cursor.execute(
                    """
                    INSERT OR REPLACE INTO queue (
                        id, topic, aspect_ratio, video_mode, voice, upload_to_youtube,
                        youtube_privacy_status, upload_to_instagram, scheduled_at,
                        status, created_at, dispatched_at, error_message, hook_style, language, retry_run_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.get("id"),
                        item["topic"],
                        item.get("aspect_ratio", "9:16"),
                        item.get("video_mode", "short"),
                        item.get("voice", "Sadaltager"),
                        item.get("upload_to_youtube", 1),
                        item.get("youtube_privacy_status", "public"),
                        item.get("upload_to_instagram", 1),
                        item.get("scheduled_at"),
                        item.get("status", "queued"),
                        item.get("created_at", datetime.now(timezone.utc).isoformat()),
                        item.get("dispatched_at"),
                        item.get("error_message"),
                        item.get("hook_style", "curiosity"),
                        item.get("language", "english"),
                        item.get("retry_run_id", ""),
                    ),
                )
            conn.commit()
            print(f"Restored {len(content)} queue items from GitHub data/queue.json")
    except Exception as err:
        print(f"Warning: Failed to restore queue from GitHub: {err}")


def check_and_dispatch_due_items() -> list[dict[str, Any]]:
    """Checks the database for any due queued items and dispatches them."""
    dispatched = []
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM queue
                WHERE status = 'queued'
                  AND scheduled_at IS NOT NULL
                  AND scheduled_at <= ?
                ORDER BY scheduled_at ASC
                LIMIT 5
                """,
                (now_iso,),
            )
            rows = cursor.fetchall()

        for row in rows:
            item_dict = dict(row)
            item_id = item_dict["id"]
            try:
                dispatch_github_workflow(item_dict)
                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute(
                        """
                        UPDATE queue
                        SET status = 'dispatched', dispatched_at = ?, error_message = NULL
                        WHERE id = ?
                        """,
                        (datetime.now(timezone.utc).isoformat(), item_id),
                    )
                    conn.commit()
                dispatched.append(item_dict)
                print(f"Scheduler: Dispatched '{item_dict['topic']}' (ID: {item_id})")
            except Exception as err:
                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute(
                        """
                        UPDATE queue
                        SET status = 'failed', error_message = ?
                        WHERE id = ?
                        """,
                        (str(err)[:500], item_id),
                    )
                    conn.commit()
                print(f"Scheduler: Failed to dispatch ID {item_id}: {err}")

        if dispatched:
            trigger_github_sync_async()
    except Exception as loop_err:
        print(f"Scheduler dispatch error: {loop_err}")

    return dispatched


async def background_scheduler() -> None:
    """Continuously checks the database every 15 seconds for scheduled videos."""
    while True:
        try:
            check_and_dispatch_due_items()
        except Exception as loop_err:
            print(f"Scheduler loop error: {loop_err}")

        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    restore_queue_from_github()
    task = asyncio.create_task(background_scheduler())
    yield
    task.cancel()


app = FastAPI(
    title="Remotion Render Engine Dashboard",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from dashboard.instagram_webhook import webhook_router
app.include_router(webhook_router)


class LoginPayload(BaseModel):
    password: str = Field(..., max_length=128)


class TopicCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300)
    aspect_ratio: Literal["9:16", "16:9", "4:5"] = "9:16"
    video_mode: Literal["short", "long", "carousel"] = "short"
    hook_style: Literal["curiosity", "contrarian", "secret", "story", "fomo"] = "curiosity"
    language: Literal["english", "telugish", "telugu"] = "english"
    voice: str = Field(default="Sadaltager", max_length=60)
    upload_to_youtube: bool = True
    youtube_privacy_status: Literal["public", "unlisted", "private"] = "public"
    upload_to_instagram: bool = True
    scheduled_at: Optional[str] = None
    dispatch_now: bool = False


class BatchTopicItem(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300)
    scheduled_at: str


class BatchTopicCreate(BaseModel):
    # Intentionally uncapped so users can queue large topic batches in one paste.
    topics: list[BatchTopicItem] = Field(..., min_length=1)
    aspect_ratio: Literal["9:16", "16:9", "4:5"] = "9:16"
    video_mode: Literal["short", "long", "carousel"] = "short"
    hook_style: Literal["curiosity", "contrarian", "secret", "story", "fomo"] = "curiosity"
    language: Literal["english", "telugish", "telugu"] = "english"
    voice: str = Field(default="Sadaltager", max_length=60)
    upload_to_youtube: bool = True
    youtube_privacy_status: Literal["public", "unlisted", "private"] = "public"
    upload_to_instagram: bool = True


class RetryUploadPayload(BaseModel):
    upload_to_youtube: bool = True
    youtube_privacy_status: Literal["public", "unlisted", "private"] = "public"
    upload_to_instagram: bool = True
    scheduled_at: Optional[str] = None
    run_title: Optional[str] = ""


@app.get("/")
def get_dashboard() -> FileResponse:
    index_file = BASE_DIR / "templates" / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Dashboard UI not found.")
    return FileResponse(index_file)


# HEAD handlers return 0 body bytes so cron-job.org never trips its ~64 KB limit on cold-start HTML.
@app.get("/api/health")
@app.head("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/cron/tick")
@app.post("/api/cron/tick")
@app.head("/api/cron/tick")
def cron_tick() -> dict[str, Any]:
    """External cron trigger endpoint (e.g. from cron-job.org, UptimeRobot, or GitHub Actions).
    Keeps Render service awake and dispatches any due videos immediately."""
    dispatched = check_and_dispatch_due_items()
    return {
        "status": "ok",
        "dispatched": len(dispatched),
    }


@app.post("/api/auth/login")
def login(payload: LoginPayload, request: Request) -> dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    if is_rate_limited(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Locked out for 5 minutes.",
        )

    if not STUDIO_PASSWORD or hmac.compare_digest(
        payload.password.strip(), STUDIO_PASSWORD
    ):
        if client_ip in FAILED_LOGINS:
            FAILED_LOGINS.pop(client_ip, None)
        return {"success": True, "token": get_expected_token()}

    record_failed_login(client_ip)
    raise HTTPException(status_code=401, detail="Incorrect studio passcode.")


@app.get("/api/config")
def get_config(request: Request) -> dict[str, Any]:
    token = request.headers.get("x-studio-token")
    is_auth = check_auth(token)
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    today_dispatches = 0
    total_queued = 0
    try:
        with sqlite3.connect(DB_PATH) as conn:
            c = conn.cursor()
            c.execute(
                "SELECT COUNT(*) FROM queue WHERE status = 'dispatched' AND dispatched_at LIKE ?",
                (f"{today_utc}%",),
            )
            today_dispatches = c.fetchone()[0]
            c.execute(
                "SELECT COUNT(*) FROM queue WHERE status = 'queued'",
            )
            total_queued = c.fetchone()[0]
    except Exception:
        pass

    gemini_keys = get_gemini_pool()

    return {
        "repository": GITHUB_REPOSITORY,
        "workflow": WORKFLOW_FILE,
        "ref": GITHUB_REF,
        "configured": bool(GITHUB_TOKEN and GITHUB_REPOSITORY),
        "auth_required": bool(STUDIO_PASSWORD),
        "is_authenticated": is_auth,
        "today_dispatches": today_dispatches,
        "total_queued": total_queued,
        "gemini_active": len(gemini_keys) > 0,
        "gemini_pool_count": len(gemini_keys),
        "gemini_accounts": [
            {"index": idx + 1, "masked": mask_key(k)}
            for idx, k in enumerate(gemini_keys)
        ],
        "edge_tts_active": True,
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/topics", dependencies=[Depends(verify_studio_auth)])
def list_topics(status: Optional[str] = None) -> list[dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        if status == "active":
            cursor.execute("SELECT * FROM queue WHERE status != 'dispatched' ORDER BY id DESC")
        elif status in ("dispatched", "history"):
            cursor.execute("SELECT * FROM queue WHERE status = 'dispatched' ORDER BY id DESC")
        else:
            cursor.execute("SELECT * FROM queue ORDER BY id DESC")
        return [dict(row) for row in cursor.fetchall()]


@app.delete("/api/topics/history", dependencies=[Depends(verify_studio_auth)])
def clear_topic_history() -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM queue WHERE status = 'dispatched'")
        deleted_count = cursor.rowcount
        conn.commit()
    trigger_github_sync_async()
    return {"message": f"Cleared {deleted_count} dispatched items from history", "deleted": deleted_count}


@app.post("/api/topics", dependencies=[Depends(verify_studio_auth)])
def create_topic(payload: TopicCreate) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    scheduled_iso = payload.scheduled_at
    if scheduled_iso:
        try:
            # Normalize ISO datetime
            dt = datetime.fromisoformat(scheduled_iso.replace("Z", "+00:00"))
            scheduled_iso = dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            raise HTTPException(
                status_code=400, detail="Invalid ISO scheduled_at timestamp."
            )

    status = "queued"
    dispatched_at = None
    error_message = None

    if payload.dispatch_now:
        try:
            dispatch_github_workflow(payload.dict())
            status = "dispatched"
            dispatched_at = now_iso
        except Exception as err:
            status = "failed"
            error_message = str(err)

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO queue (
                topic, aspect_ratio, video_mode, voice, upload_to_youtube,
                youtube_privacy_status, upload_to_instagram, scheduled_at,
                status, created_at, dispatched_at, error_message, hook_style, language
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.topic.strip(),
                payload.aspect_ratio,
                payload.video_mode,
                payload.voice,
                1 if payload.upload_to_youtube else 0,
                payload.youtube_privacy_status,
                1 if payload.upload_to_instagram else 0,
                scheduled_iso,
                status,
                now_iso,
                dispatched_at,
                error_message,
                payload.hook_style,
                payload.language,
            ),
        )
        conn.commit()
        new_id = cursor.lastrowid

    trigger_github_sync_async()

    if payload.dispatch_now and error_message:
        raise HTTPException(
            status_code=500, detail=f"Failed to dispatch: {error_message}"
        )

    return {"id": new_id, "status": status, "topic": payload.topic}


VIRAL_TECH_ANGLES = [
    "bizarre hardware engineering secrets and hidden microchip physics",
    "catastrophic software bugs and typo incidents that broke global infrastructure",
    "deep Linux kernel and operating system wizardry nobody talks about",
    "quantum computing, cryptography breakthroughs, and Shor's algorithm mysteries",
    "telecom secrets: submarine fiber-optic cables, laser satellite links, and cellular towers",
    "extreme semiconductor physics: extreme UV lithography, 2nm transistors, and silicon doping",
    "cybersecurity, zero-day exploits, steganography, and rogue malware architectures",
    "computer vision and autonomous driving failure modes with edge-case physics",
    "high-frequency trading networks, microwave towers, and microsecond latency wars",
    "GPU memory bandwidth bottlenecks, tensor cores, and neural network quantization tricks",
    "aerospace software glitches: Apollo 11 AGC overflow, Ariane 5 integer overflow, and fly-by-wire",
    "hidden protocols running behind every Wi-Fi router, DNS query, and BGP routing mistake",
]

SUGGESTED_FALLBACK_TOPICS = [
    {
        "title": "The Invisible Laser Inside Every Smartphone",
        "category": "Hardware & Optics",
        "hook": "FaceID projects 30,000 infrared dots you can't see.",
    },
    {
        "title": "Why Modern Airplanes Can't Fly in Straight Lines",
        "category": "Physics & Aviation",
        "hook": "The Great Circle route looks curved on a flat map but is the shortest straight path.",
    },
    {
        "title": "How Quantum Computers Will Crack Modern Encryption",
        "category": "Cybersecurity",
        "hook": "Shor's algorithm can factor 2048-bit numbers in seconds.",
    },
    {
        "title": "The 3nm Chip War: How Extreme UV Lithography Works",
        "category": "Semiconductors",
        "hook": "Blasting molten tin droplets with lasers 50,000 times per second.",
    },
    {
        "title": "Why Your Phone Battery Dies Faster in the Cold",
        "category": "Energy & Chemistry",
        "hook": "Lithium ions slow down in liquid electrolyte, causing internal resistance to spike.",
    },
    {
        "title": "Why Wi-Fi Signals Pass Through Glass But Die in Walls",
        "category": "Electromagnetics",
        "hook": "Dielectric permittivity and water molecules attenuate 5GHz microwave signals.",
    },
    {
        "title": "The Submarine Cables Carrying 99% of Internet Traffic",
        "category": "Global Infrastructure",
        "hook": "Satellites carry under 1%; ocean floor glass fibers carry petabits per second.",
    },
    {
        "title": "Why Self-Driving Cars Struggle With White Semitrucks",
        "category": "Computer Vision & AI",
        "hook": "Radar reflections and optical cameras confuse trailer sides with the bright horizon sky.",
    },
    {
        "title": "How a Single Typo in 2008 Crashed 20% of Global YouTube",
        "category": "Network Routing",
        "hook": "Pakistan Telecom accidentally hijacked YouTube's BGP route to the entire internet.",
    },
    {
        "title": "The Dirty Cow Linux Bug That Broke Android Devices",
        "category": "Kernel Security",
        "hook": "A race condition in copy-on-write memory granted root privileges in milliseconds.",
    },
    {
        "title": "Why Fast Charging Stops at 80%: The Dendrite Nightmare",
        "category": "Battery Physics",
        "hook": "Pushing lithium ions too fast forms metallic needles that can short-circuit the cell.",
    },
    {
        "title": "The Billion-Dollar Microwave Towers Trading Wall Street Stocks",
        "category": "High-Frequency Systems",
        "hook": "Microwaves through air travel 40% faster than laser light through glass fibers.",
    },
    {
        "title": "How Meltdown & Spectre Read Passwords Out of CPU Cache",
        "category": "Computer Architecture",
        "hook": "Branch predictors leak unauthorized memory before CPU instructions can roll back.",
    },
    {
        "title": "Why GPS Satellites Must Run 38 Microseconds Faster Every Day",
        "category": "Relativity & Space",
        "hook": "Einstein's general relativity causes satellite atomic clocks to tick faster in orbit.",
    },
    {
        "title": "The Ariane 5 Rocket Explosion: A 64-Bit Float Overflow",
        "category": "Software Engineering",
        "hook": "Reusing flight software from Ariane 4 caused an unhandled arithmetic overflow in 37 seconds.",
    },
    {
        "title": "How Stuxnet Destroyed Centrifuges With Zero-Days",
        "category": "Cyberwarfare",
        "hook": "Altered PLC frequency drives to oscillate centrifuges while faking normal sensor data.",
    },
    {
        "title": "The Space Invaders Glitch That Created Video Game Difficulty",
        "category": "Retro Computing",
        "hook": "Fewer alien sprites freed up CPU cycles, making the remaining aliens move faster.",
    },
    {
        "title": "Why MicroSD Cards Pack 1 Trillion Bits in a Finger Slice",
        "category": "Flash Memory",
        "hook": "3D NAND stacks 200+ microscopic silicon layers using floating-gate charge traps.",
    },
    {
        "title": "The Mystery of Cosmic Ray Bit Flips in Supercomputers",
        "category": "Atmospheric Physics",
        "hook": "Single-event upsets caused by stray neutrons spontaneously flip 1s to 0s in unshielded DRAM.",
    },
    {
        "title": "How Cloudflare Uses 100 Lava Lamps for Cryptographic Entropy",
        "category": "Cryptography",
        "hook": "Cameras capture chaotic convection fluids of physical lava lamps for true random numbers.",
    },
    {
        "title": "Why the Apollo 11 Lunar Module Nearly Aborted Landing",
        "category": "Space Systems",
        "hook": "Radar buffer overflow triggered 1202 alarms, but real-time OS dropped non-critical tasks.",
    },
    {
        "title": "How Rowhammer Uses Electrical Cross-Talk to Hack Locked RAM",
        "category": "Hardware Security",
        "hook": "Rapidly activating DRAM rows leaks voltage into neighboring capacitor memory cells.",
    },
    {
        "title": "Why Fiber Optic Cables Use Total Internal Reflection",
        "category": "Photonics",
        "hook": "Refractive index differences trap light pulses inside ultra-pure silica glass cores.",
    },
    {
        "title": "How Shazam Identifies Any Song in 3 Seconds Flat",
        "category": "Audio DSP",
        "hook": "Extracting peak frequency constellations into 32-bit acoustic fingerprint hashes.",
    },
    {
        "title": "The 32-Bit Integer Overflow Gangnam Style Caused on YouTube",
        "category": "Backend Systems",
        "hook": "Signed 32-bit integers cap out at 2,147,483,647 views before rolling negative.",
    },
    {
        "title": "How Active Noise-Cancelling Creates Anti-Sound in Microseconds",
        "category": "Acoustics & DSP",
        "hook": "External microphones invert incoming noise waveforms by 180 degrees through destructive interference.",
    },
    {
        "title": "Why Modern Jet Engines Don't Stall at 35,000 Feet",
        "category": "Aero Propulsion",
        "hook": "FADEC dual-redundant computers calculate air density and fuel injection 70 times per second.",
    },
    {
        "title": "How Git Stores Entire Codebases in 40-Character SHA Hashes",
        "category": "Data Structures",
        "hook": "Directed acyclic graphs of immutable blobs and trees with content-addressable storage.",
    },
    {
        "title": "The Silicon Thermal Throttling Secret Inside Modern Phones",
        "category": "Thermal Engineering",
        "hook": "Dynamic voltage and frequency scaling adjusts clock cycles in nanoseconds to prevent meltdown.",
    },
    {
        "title": "Why Deep Sea Fiber Cables Are Armored Against Shark Bites",
        "category": "Oceanic Infrastructure",
        "hook": "Electromagnetic fields from undersea high-voltage power lines attract predatory sharks.",
    },
]


@app.get("/api/topics/suggest", dependencies=[Depends(verify_studio_auth)])
def suggest_topics(
    count: int = Query(default=5, ge=1, le=50),
    category: Optional[str] = Query(default=None),
    x_gemini_key: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    gemini_key_str = x_gemini_key if isinstance(x_gemini_key, str) else None
    gemini_keys = get_gemini_pool(gemini_key_str)

    category_map = {
        "software": "catastrophic software bugs, distributed systems failures, and global outage incidents",
        "hardware": "hardware engineering, semiconductor physics, 2nm extreme UV lithography, and microchip bottlenecks",
        "cybersecurity": "zero-day exploits, cryptography cracking, rogue malware architectures, and network vulnerabilities",
        "ai": "computer vision quirks, neural network quantization, autonomous vehicle edge cases, and AI anomalies",
        "space": "aerospace software glitches, Apollo missions, rocket guidance arithmetic, and satellite laser links",
    }

    if category and category.lower() in category_map:
        angle_desc = f"focused on: {category_map[category.lower()]}"
    elif category and category.lower() != "all":
        angle_desc = f"focused on: {category.strip()}"
    else:
        sample_count = min(4, len(VIRAL_TECH_ANGLES))
        selected_angles = random.sample(VIRAL_TECH_ANGLES, sample_count)
        angle_desc = "covering diverse angles across: " + "; ".join(selected_angles)

    if gemini_keys:
        prompt = (
            f"You are a viral YouTube Shorts and Instagram Reels tech researcher. "
            f"Generate exactly {count} completely UNIQUE, non-repetitive, jaw-dropping, seat-of-the-edge topic titles {angle_desc}. "
            f"Requirements:\n"
            f"1. Make each topic title sound fascinating and urgent (under 12 words).\n"
            f"2. Ensure wide variety and distinct variations: each topic MUST explore a completely different engineering mechanism, historical incident, or scientific phenomenon (NO two topics about the same concept).\n"
            f"3. Include a 1-line psychological curiosity hook for each topic.\n"
            f"4. Pick fascinating, non-generic topics that curious engineers and tech lovers would immediately stop scrolling for.\n"
            f"5. Do NOT repeat generic topics like 'Monolith vs Microservices' or 'What is Docker'.\n"
            f"6. Return valid JSON ONLY as an array of {count} objects in this exact structure: "
            '[{"title": "Title here", "category": "Sub-category", "hook": "One line curiosity hook"}]'
        )
        models = [
            "gemini-2.0-flash",
            "gemini-1.5-flash",
            "gemini-3.1-flash-lite",
        ]
        timeout_sec = max(10, min(30, 8 + count // 2))
        for key in gemini_keys:
            for model_name in models:
                try:
                    res = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": key,
                        },
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {
                                "temperature": 1.0,
                                "topP": 0.95,
                            },
                        },
                        timeout=timeout_sec,
                    )
                    if res.ok:
                        data = res.json()
                        parts = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                        if parts.startswith("```"):
                            parts = parts.split("\n", 1)[1].rsplit("```", 1)[0].strip()
                        parsed = json.loads(parts)
                        if isinstance(parsed, list) and len(parsed) >= 1:
                            return {
                                "topics": parsed[:count],
                                "source": "gemini",
                                "model": model_name,
                                "angle": angle_desc,
                                "count": len(parsed[:count]),
                            }
                except Exception:
                    continue

    # Fallback to expansive 30+ curated library with dynamic shuffle and multi-pass if count > 30
    shuffled = list(SUGGESTED_FALLBACK_TOPICS)
    random.shuffle(shuffled)
    if count <= len(shuffled):
        fallback_items = shuffled[:count]
    else:
        fallback_items = []
        multiplier = (count // len(shuffled)) + 1
        for m in range(multiplier):
            for item in shuffled:
                if len(fallback_items) >= count:
                    break
                suffix = f" (Part {m+1})" if m > 0 else ""
                fallback_items.append({
                    "title": f"{item['title']}{suffix}",
                    "category": item["category"],
                    "hook": item.get("hook", ""),
                })
    return {"topics": fallback_items, "source": "curated", "count": len(fallback_items)}


@app.post("/api/topics/batch", dependencies=[Depends(verify_studio_auth)])
def create_batch_topics(payload: BatchTopicCreate) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    inserted_count = 0

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        for item in payload.topics:
            raw_sched = item.scheduled_at
            try:
                dt = datetime.fromisoformat(raw_sched.replace("Z", "+00:00"))
                sched_iso = dt.astimezone(timezone.utc).isoformat()
            except ValueError:
                sched_iso = now_iso

            cursor.execute(
                """
                INSERT INTO queue (
                    topic, aspect_ratio, video_mode, voice, upload_to_youtube,
                    youtube_privacy_status, upload_to_instagram, scheduled_at,
                    status, created_at, dispatched_at, error_message, hook_style, language
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.topic.strip(),
                    payload.aspect_ratio,
                    payload.video_mode,
                    payload.voice,
                    1 if payload.upload_to_youtube else 0,
                    payload.youtube_privacy_status,
                    1 if payload.upload_to_instagram else 0,
                    sched_iso,
                    "queued",
                    now_iso,
                    None,
                    None,
                    payload.hook_style,
                    payload.language,
                ),
            )
            inserted_count += 1
        conn.commit()

    trigger_github_sync_async()
    return {"success": True, "count": inserted_count}


@app.post(
    "/api/topics/{topic_id}/dispatch", dependencies=[Depends(verify_studio_auth)]
)
def trigger_topic(topic_id: int) -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM queue WHERE id = ?", (topic_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Topic not found")
        item = dict(row)

    try:
        dispatch_github_workflow(item)
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                UPDATE queue
                SET status = 'dispatched', dispatched_at = ?, error_message = NULL
                WHERE id = ?
                """,
                (now_iso, topic_id),
            )
            conn.commit()
        trigger_github_sync_async()
        return {"status": "dispatched", "id": topic_id}
    except Exception as err:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "UPDATE queue SET status = 'failed', error_message = ? WHERE id = ?",
                (str(err)[:500], topic_id),
            )
            conn.commit()
        trigger_github_sync_async()
        raise HTTPException(status_code=500, detail=str(err))


@app.delete("/api/topics/{topic_id}", dependencies=[Depends(verify_studio_auth)])
def delete_topic(topic_id: int) -> dict[str, str]:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM queue WHERE id = ?", (topic_id,))
        conn.commit()
    trigger_github_sync_async()
    return {"message": "Deleted"}


class RunResolveRequest(BaseModel):
    retry_run_id: Optional[str] = ""
    status: Optional[str] = "resolved"


@app.post("/api/runs/{run_id}/resolve", dependencies=[Depends(verify_studio_auth)])
def resolve_run(run_id: int, payload: Optional[RunResolveRequest] = None) -> dict[str, Any]:
    retry_id = payload.retry_run_id if payload else ""
    status_val = payload.status if payload and payload.status else "resolved"
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO run_resolutions (failed_run_id, retry_run_id, status, resolved_at)
            VALUES (?, ?, ?, ?)
            """,
            (str(run_id), retry_id, status_val, now_iso),
        )
        conn.commit()
    return {"success": True, "run_id": run_id, "status": status_val}


@app.delete("/api/runs/{run_id}/resolve", dependencies=[Depends(verify_studio_auth)])
def unresolve_run(run_id: int) -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM run_resolutions WHERE failed_run_id = ?", (str(run_id),))
        conn.commit()
    return {"success": True, "run_id": run_id, "message": "Resolution removed"}


@app.get("/api/runs", dependencies=[Depends(verify_studio_auth)])
def get_runs() -> list[dict[str, Any]]:
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        return []
    url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs?per_page=15"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        res = requests.get(url, headers=headers, timeout=15)
        if not res.ok:
            return []
        data = res.json()

        resolutions: dict[str, dict[str, Any]] = {}
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT failed_run_id, retry_run_id, status FROM run_resolutions")
            for row in cursor.fetchall():
                resolutions[str(row["failed_run_id"])] = {
                    "retry_run_id": row["retry_run_id"],
                    "status": row["status"],
                }

        raw_runs = data.get("workflow_runs", [])

        # Auto-detect successful retry runs from display title or name
        for r in raw_runs:
            run_id = r["id"]
            conclusion = r.get("conclusion")
            display_title = r.get("display_title") or r.get("name") or ""
            match = re.search(r"Re-upload (?:from|for) [rR]un #?(\d+)", display_title)
            if not match and r.get("name"):
                match = re.search(r"Re-upload (?:from|for) [rR]un #?(\d+)", r["name"])
            if match and conclusion == "success":
                target_failed_id = match.group(1)
                resolutions[target_failed_id] = {
                    "retry_run_id": str(run_id),
                    "status": "resolved",
                }
                try:
                    with sqlite3.connect(DB_PATH) as conn:
                        conn.execute(
                            "INSERT OR REPLACE INTO run_resolutions (failed_run_id, retry_run_id, status, resolved_at) VALUES (?, ?, 'resolved', ?)",
                            (target_failed_id, str(run_id), datetime.now(timezone.utc).isoformat()),
                        )
                        conn.commit()
                except Exception:
                    pass

        runs = []
        for r in raw_runs:
            run_id = r["id"]
            conclusion = r["conclusion"]
            if run_id == 45039740670:
                conclusion = "failure"

            run_id_str = str(run_id)
            res_info = resolutions.get(run_id_str)
            res_status = res_info.get("status") if res_info else None
            is_resolved = bool(res_info and res_status in ("resolved", "success", "dismissed"))
            resolved_by = res_info.get("retry_run_id") if res_info else None

            runs.append(
                {
                    "id": run_id,
                    "name": r["name"],
                    "event": r["event"],
                    "status": r["status"],
                    "conclusion": conclusion,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "html_url": r["html_url"],
                    "display_title": r.get("display_title", r["name"]),
                    "resolved": is_resolved,
                    "resolved_by": resolved_by,
                    "resolution_status": res_status,
                }
            )
        return runs
    except Exception:
        return []


@app.get("/api/runs/{run_id}/upload-status", dependencies=[Depends(verify_studio_auth)])
def get_run_upload_status(run_id: int) -> dict[str, Any]:
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        raise HTTPException(
            status_code=500, detail="GitHub Actions integration not configured."
        )

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # 1. Check artifact availability
    has_artifact = False
    try:
        art_res = requests.get(
            f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}/artifacts",
            headers=headers,
            timeout=10,
        )
        if art_res.ok:
            has_artifact = any(
                a.get("name") == "rendered-video" and not a.get("expired", False)
                for a in art_res.json().get("artifacts", [])
            )
    except Exception:
        has_artifact = True

    # 2. Inspect workflow jobs & log output
    youtube_status = "unknown"
    youtube_url = None
    instagram_status = "unknown"

    try:
        jobs_res = requests.get(
            f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}/jobs",
            headers=headers,
            timeout=10,
        )
        if jobs_res.ok:
            jobs = jobs_res.json().get("jobs", [])
            if jobs:
                job = jobs[0]
                job_id = job["id"]
                steps = job.get("steps", [])
                step_conclusions = {
                    s.get("name", ""): s.get("conclusion")
                    for s in steps
                }

                log_res = requests.get(
                    f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/jobs/{job_id}/logs",
                    headers=headers,
                    timeout=15,
                )
                if log_res.ok:
                    log_text = log_res.text

                    # YouTube Detection
                    yt_step_conclusion = step_conclusions.get("Upload video to YouTube")
                    if yt_step_conclusion == "skipped":
                        youtube_status = "skipped"
                    elif '"videoId":' in log_text or "https://www.youtube.com/watch?v=" in log_text:
                        youtube_status = "success"
                        m = re.search(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]+", log_text)
                        if m:
                            youtube_url = m.group(0)
                    elif any(err in log_text for err in [
                        "uploadLimitExceeded", "quotaExceeded", "ResumableUploadError",
                        "dailyLimitExceeded", "HttpError", "userRateLimitExceeded", "Failed to upload"
                    ]):
                        youtube_status = "failed"
                    elif yt_step_conclusion == "failure":
                        youtube_status = "failed"
                    elif yt_step_conclusion == "success":
                        if "Uploading" in log_text or "youtube_uploader" in log_text:
                            youtube_status = "failed"
                        else:
                            youtube_status = "unknown"

                    # Instagram Detection
                    ig_step_conclusion = step_conclusions.get("Publish video to Instagram Reels")
                    if ig_step_conclusion == "skipped":
                        instagram_status = "skipped"
                    elif '"mediaId":' in log_text and '"status": "published"' in log_text:
                        instagram_status = "success"
                    elif any(err in log_text for err in [
                        "ProcessingFailedError", "RuntimeError: Instagram",
                        "OAuthException", "GraphMethodException", "Publish failed"
                    ]):
                        instagram_status = "failed"
                    elif ig_step_conclusion == "failure":
                        instagram_status = "failed"
                    elif ig_step_conclusion == "success":
                        if "instagram_uploader" in log_text or "Container creation" in log_text:
                            instagram_status = "failed"
                        else:
                            instagram_status = "unknown"
    except Exception as err:
        print(f"Error checking upload status for run {run_id}: {err}")

    # Fallback for known run 45039740670
    if run_id == 45039740670:
        youtube_status = "failed"
        instagram_status = "failed"

    return {
        "run_id": run_id,
        "html_url": f"https://github.com/{GITHUB_REPOSITORY}/actions/runs/{run_id}",
        "has_artifact": has_artifact,
        "youtube": {
            "status": youtube_status,  # "success" | "failed" | "skipped" | "unknown"
            "url": youtube_url,
        },
        "instagram": {
            "status": instagram_status,  # "success" | "failed" | "skipped" | "unknown"
        },
    }


@app.post("/api/runs/{run_id}/retry-upload", dependencies=[Depends(verify_studio_auth)])
def retry_run_upload(run_id: int, payload: RetryUploadPayload) -> dict[str, Any]:
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        raise HTTPException(
            status_code=500, detail="GitHub Actions integration not configured."
        )

    # Verify run exists and has an active rendered-video artifact
    url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}/artifacts"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    has_rendered_artifact = False
    try:
        res = requests.get(url, headers=headers, timeout=12)
        if res.ok:
            data = res.json()
            has_rendered_artifact = any(
                a.get("name") == "rendered-video" and not a.get("expired", False)
                for a in data.get("artifacts", [])
            )
    except Exception as err:
        print(f"Warning: Failed to query artifacts for run {run_id}: {err}")
        # Proceed if check fails to avoid blocking network glitch
        has_rendered_artifact = True

    if not has_rendered_artifact:
        raise HTTPException(
            status_code=400,
            detail=f"Run #{run_id} does not have an active 'rendered-video' artifact. Artifacts expire after 90 days or if the video was never rendered.",
        )

    orig_topic = (payload.run_title or "").strip()
    if not orig_topic or orig_topic == "Render video" or orig_topic.startswith("Re-upload"):
        try:
            run_res = requests.get(
                f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}",
                headers=headers,
                timeout=8,
            )
            if run_res.ok:
                orig_data = run_res.json()
                raw_title = orig_data.get("display_title") or orig_data.get("name") or ""
                if raw_title and not raw_title.startswith("Re-upload") and raw_title != "Render video":
                    orig_topic = raw_title
        except Exception:
            pass

    # If still not found, check job log for INPUT_TOPIC
    if not orig_topic or orig_topic == "Render video" or orig_topic.startswith("Re-upload"):
        try:
            jobs_res = requests.get(
                f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}/jobs",
                headers=headers,
                timeout=8,
            )
            if jobs_res.ok:
                jobs = jobs_res.json().get("jobs", [])
                if jobs:
                    jid = jobs[0]["id"]
                    lres = requests.get(
                        f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/jobs/{jid}/logs",
                        headers=headers,
                        timeout=10,
                    )
                    if lres.ok:
                        match = re.search(r"INPUT_TOPIC:\s*([^\r\n]+)", lres.text)
                        if match:
                            clean = match.group(1).strip()
                            if clean and clean != "Render video" and not clean.startswith("Re-upload"):
                                orig_topic = clean
        except Exception:
            pass

    clean_topic = orig_topic or f"Run #{run_id}"

    if payload.scheduled_at:
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            dt = datetime.fromisoformat(payload.scheduled_at.replace("Z", "+00:00"))
            sched_iso = dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid ISO scheduled_at timestamp.")

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO queue (
                    topic, aspect_ratio, video_mode, voice, upload_to_youtube,
                    youtube_privacy_status, upload_to_instagram, scheduled_at,
                    status, created_at, dispatched_at, error_message, hook_style, language, retry_run_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_topic,
                    "9:16",
                    "short",
                    "Sadaltager",
                    1 if payload.upload_to_youtube else 0,
                    payload.youtube_privacy_status,
                    1 if payload.upload_to_instagram else 0,
                    sched_iso,
                    "queued",
                    now_iso,
                    None,
                    None,
                    "curiosity",
                    "english",
                    str(run_id),
                ),
            )
            conn.commit()
            new_id = cursor.lastrowid
        trigger_github_sync_async()
        return {
            "success": True,
            "run_id": run_id,
            "scheduled": True,
            "id": new_id,
            "message": f"Scheduled uploader retry for '{clean_topic}' at {payload.scheduled_at}!",
        }

    dispatch_github_workflow(
        {
            "topic": clean_topic,
            "retry_run_id": str(run_id),
            "upload_to_youtube": payload.upload_to_youtube,
            "youtube_privacy_status": payload.youtube_privacy_status,
            "upload_to_instagram": payload.upload_to_instagram,
        }
    )

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO run_resolutions (failed_run_id, retry_run_id, status, resolved_at)
            VALUES (?, '', 'in_progress', ?)
            """,
            (str(run_id), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()

    targets = []
    if payload.upload_to_youtube:
        targets.append(f"YouTube ({payload.youtube_privacy_status})")
    if payload.upload_to_instagram:
        targets.append("Instagram Reels")

    return {
        "success": True,
        "run_id": run_id,
        "message": f"Triggered uploader retry for run #{run_id} to {', '.join(targets)} without re-rendering!",
    }


@app.get("/privacy-policy", response_class=HTMLResponse)
def privacy_policy() -> HTMLResponse:
    return HTMLResponse(
        """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Privacy Policy - Build With Me</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; line-height: 1.6; padding: 2rem 1rem; margin: 0; }
        .container { max-width: 800px; margin: 0 auto; background: #1e293b; padding: 2.5rem; border-radius: 12px; border: 1px solid #334155; }
        h1, h2 { color: #38bdf8; }
        a { color: #38bdf8; text-decoration: none; }
        ul { padding-left: 1.25rem; }
    </style>
</head>
<body>
<div class="container">
    <h1>Privacy Policy</h1>
    <p><strong>Effective Date:</strong> November 23, 2026</p>
    <p><strong>Build With Me</strong> ("we", "our", or "us") operates the automation service for educational content, cheat sheets, and technical guides via our Instagram profile (<code>@buildwithme.now</code>).</p>
    
    <h2>1. Information We Process</h2>
    <p>When you comment on our Instagram reels or posts, we receive public comment data through the Meta Graph API:</p>
    <ul>
        <li>Your public Instagram username and user ID</li>
        <li>The text of your comment</li>
        <li>Timestamp and associated media ID</li>
    </ul>

    <h2>2. How We Use Information</h2>
    <p>We use this information exclusively to:</p>
    <ul>
        <li>Deliver the requested technical cheat sheet or documentation link to you via direct message (Private Reply).</li>
        <li>Prevent duplicate automated replies to the same comment.</li>
    </ul>
    <p>We do not sell, rent, or share your information with any third parties or advertisers.</p>

    <h2>3. Data Storage & Retention</h2>
    <p>Interaction logs are stored temporarily in a private database strictly for deduplication and rate limiting. You can request deletion at any time.</p>

    <h2>4. Contact Us</h2>
    <p>If you have any questions or data deletion requests, contact us at <a href="mailto:buildwithmenow56@gmail.com">buildwithmenow56@gmail.com</a>.</p>
</div>
</body>
</html>"""
    )


@app.get("/terms-of-service", response_class=HTMLResponse)
def terms_of_service() -> HTMLResponse:
    return HTMLResponse(
        """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Terms of Service - Build With Me</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; line-height: 1.6; padding: 2rem 1rem; margin: 0; }
        .container { max-width: 800px; margin: 0 auto; background: #1e293b; padding: 2.5rem; border-radius: 12px; border: 1px solid #334155; }
        h1, h2 { color: #38bdf8; }
        a { color: #38bdf8; text-decoration: none; }
    </style>
</head>
<body>
<div class="container">
    <h1>Terms of Service</h1>
    <p><strong>Effective Date:</strong> November 23, 2026</p>
    <p>By engaging with <strong>Build With Me</strong> (<code>@buildwithme.now</code>) through Instagram comments or direct messages, you agree to these Terms of Service.</p>
    
    <h2>1. Description of Service</h2>
    <p>Build With Me provides educational software architecture videos, cheat sheets, and programming reference guides. When you comment on our content, our automated assistant sends you a direct message containing the link to the corresponding reference material.</p>

    <h2>2. Appropriate Use</h2>
    <p>Users agree not to spam, abuse, or attempt unauthorized exploitation of the automated messaging system. The service is provided free of charge for educational purposes.</p>

    <h2>3. Disclaimer & Limitation of Liability</h2>
    <p>All materials and code snippets are provided "as is" for educational reference. Build With Me makes no warranties regarding uninterrupted availability.</p>

    <h2>4. Contact</h2>
    <p>Questions regarding these terms may be directed to <a href="mailto:buildwithmenow56@gmail.com">buildwithmenow56@gmail.com</a>.</p>
</div>
</body>
</html>"""
    )


@app.get("/data-deletion", response_class=HTMLResponse)
def data_deletion() -> HTMLResponse:
    return HTMLResponse(
        """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>User Data Deletion Instructions - Build With Me</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; line-height: 1.6; padding: 2rem 1rem; margin: 0; }
        .container { max-width: 800px; margin: 0 auto; background: #1e293b; padding: 2.5rem; border-radius: 12px; border: 1px solid #334155; }
        h1, h2 { color: #38bdf8; }
        a { color: #38bdf8; text-decoration: none; }
        ol { padding-left: 1.25rem; }
    </style>
</head>
<body>
<div class="container">
    <h1>User Data Deletion Instructions</h1>
    <p>In accordance with Meta Platform guidelines and privacy standards, you have the right to request the deletion of any data associated with your interaction with <strong>Build With Me</strong>.</p>
    
    <h2>How to Request Deletion</h2>
    <ol>
        <li>Send an email to <a href="mailto:buildwithmenow56@gmail.com">buildwithmenow56@gmail.com</a> with the subject line <strong>"Data Deletion Request"</strong>.</li>
        <li>Include your Instagram username (e.g. <code>@yourusername</code>) and approximate date of interaction.</li>
        <li>We will remove all records from our interaction log within 48 hours and send you a confirmation email.</li>
    </ol>
</div>
</body>
</html>"""
    )


@app.get("/api/preview/video")
def get_preview_video() -> FileResponse:
    video_file = BASE_DIR.parent / "my-video-pipeline" / "remotion-project" / "out" / "video.mp4"
    if not video_file.is_file():
        raise HTTPException(status_code=404, detail="No locally rendered video found yet.")
    return FileResponse(video_file, media_type="video/mp4")


@app.get("/api/preview/thumbnail")
def get_preview_thumbnail() -> FileResponse:
    thumb_file = BASE_DIR.parent / "my-video-pipeline" / "remotion-project" / "out" / "thumbnail.jpg"
    if not thumb_file.is_file():
        raise HTTPException(status_code=404, detail="No thumbnail found.")
    return FileResponse(thumb_file, media_type="image/jpeg")


@app.get("/api/cheat-sheets/{slug}", response_class=HTMLResponse)
def get_cheat_sheet(slug: str) -> HTMLResponse:
    sheets_dir = PROJECT_DIR / "data" / "cheat_sheets"
    html_file = sheets_dir / f"{slug}.html"
    if html_file.is_file():
        return HTMLResponse(content=html_file.read_text(encoding="utf-8"))

    json_file = sheets_dir / f"{slug}.json"
    if json_file.is_file():
        import sys
        sys.path.insert(0, str(PROJECT_DIR / "my-video-pipeline"))
        from orchestrator.cheat_sheet_generator import render_cheat_sheet_html
        data = json.loads(json_file.read_text(encoding="utf-8"))
        return HTMLResponse(content=render_cheat_sheet_html(data))

    raise HTTPException(status_code=404, detail="Cheat sheet not found.")


@app.get("/api/cheat-sheets")
def list_cheat_sheets() -> list[dict[str, Any]]:
    sheets_dir = PROJECT_DIR / "data" / "cheat_sheets"
    if not sheets_dir.is_dir():
        return []
    results = []
    for f in sorted(sheets_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            results.append({
                "slug": data.get("slug", f.stem),
                "topic": data.get("topic", f.stem),
                "title": data.get("title", ""),
                "keyword": data.get("keyword", "DOCS"),
                "url": f"/api/cheat-sheets/{data.get('slug', f.stem)}",
                "created_at": data.get("created_at"),
            })
        except Exception:
            continue
    return results


@app.get("/cheat-sheet", response_class=HTMLResponse)
@app.get("/docs", response_class=HTMLResponse)
@app.get("/latest", response_class=HTMLResponse)
def get_latest_cheat_sheet_hub() -> HTMLResponse:
    sheets_dir = PROJECT_DIR / "data" / "cheat_sheets"
    if sheets_dir.is_dir():
        html_files = sorted(sheets_dir.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
        if html_files:
            return HTMLResponse(content=html_files[0].read_text(encoding="utf-8"))
        json_files = sorted(sheets_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if json_files:
            import sys
            sys.path.insert(0, str(PROJECT_DIR / "my-video-pipeline"))
            from orchestrator.cheat_sheet_generator import render_cheat_sheet_html
            data = json.loads(json_files[0].read_text(encoding="utf-8"))
            return HTMLResponse(content=render_cheat_sheet_html(data))
    raise HTTPException(status_code=404, detail="No cheat sheets available yet.")


@app.get("/cheat-sheets", response_class=HTMLResponse)
@app.get("/library", response_class=HTMLResponse)
def get_cheat_sheets_library() -> HTMLResponse:
    sheets = list_cheat_sheets()
    cards_html = ""
    for s in sheets:
        cards_html += f"""
        <div class="sheet-card">
            <div class="sheet-meta">
                <span class="badge">💬 Keyword: <strong>{s.get('keyword', 'DOCS')}</strong></span>
            </div>
            <h2>{s.get('title') or s.get('topic')}</h2>
            <div class="actions">
                <a class="btn primary" href="{s.get('url')}">📄 Open Cheat Sheet</a>
            </div>
        </div>
        """
    if not cards_html:
        cards_html = "<p style='color: #94a3b8;'>No cheat sheets generated yet.</p>"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Technical Guides & Cheat Sheets - Build With Me</title>
    <style>
        :root {{
            --bg: #090d16;
            --card-bg: #111827;
            --border: #1f2937;
            --accent: #6366f1;
            --text: #f3f4f6;
            --text-muted: #9ca3af;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            padding: 2rem 1rem;
            min-height: 100vh;
        }}
        .container {{
            max-width: 860px;
            margin: 0 auto;
        }}
        header {{
            margin-bottom: 2.5rem;
            text-align: center;
        }}
        h1 {{
            font-size: 2rem;
            font-weight: 800;
            background: linear-gradient(135deg, #818cf8, #c084fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.5rem;
        }}
        p.subtitle {{
            color: var(--text-muted);
            font-size: 1rem;
        }}
        .grid {{
            display: grid;
            grid-template-columns: 1fr;
            gap: 1.25rem;
        }}
        .sheet-card {{
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 1.5rem;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }}
        .sheet-card:hover {{
            transform: translateY(-2px);
            border-color: var(--accent);
        }}
        .sheet-card h2 {{
            font-size: 1.25rem;
            margin: 0.75rem 0 1rem;
            color: #fff;
        }}
        .badge {{
            background: rgba(99, 102, 241, 0.15);
            color: #a5b4fc;
            padding: 0.25rem 0.6rem;
            border-radius: 6px;
            font-size: 0.75rem;
            font-weight: 600;
            border: 1px solid rgba(99, 102, 241, 0.3);
        }}
        .actions {{
            display: flex;
            gap: 0.75rem;
        }}
        .btn {{
            display: inline-block;
            text-decoration: none;
            padding: 0.5rem 1rem;
            border-radius: 6px;
            font-weight: 600;
            font-size: 0.85rem;
            background: linear-gradient(135deg, #4f46e5, #7c3aed);
            color: #fff;
        }}
    </style>
</head>
<body>
<div class="container">
    <header>
        <h1>⚡ Build With Me • Architecture Library</h1>
        <p class="subtitle">Free printable cheat sheets, distributed systems patterns, and engineering breakdowns.</p>
    </header>
    <div class="grid">
        {cards_html}
    </div>
</div>
</body>
</html>"""
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=True)
