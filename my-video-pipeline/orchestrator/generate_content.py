import argparse
import asyncio
import base64
import colorsys
import hashlib
import json
import math
import os
import random
import re
import subprocess
import time
import warnings
import wave
from io import BytesIO
from pathlib import Path
from typing import Any

import edge_tts
import requests
from dotenv import load_dotenv


class QuotaExceededError(RuntimeError):
    pass


VISUAL_TYPES = {"hook", "comparison", "flow", "chart", "network", "closing"}
SCENE_TYPES = {
    "hook",
    "comparison",
    "code",
    "stat",
    "diagram",
    "visual",
    "3d-hologram",
    "isometric-circuit",
    "neural-synapse",
    "code-terminal",
    "dynamic",
}
VISUAL_STYLES = {"cyber", "ember", "forest", "violet"}
SCENE_MOTIONS = {"rise", "slide-left", "slide-right", "zoom", "float", "3d-swoop", "tilt-down"}
SCENE_EFFECTS = {"glow", "orbit", "ripple", "particles", "bokeh"}
VIDEO_MODES = {"short", "long"}
SHORT_FORM_SCENE_COUNT = 10
LONG_FORM_CHAPTER_COUNT = 6
LONG_FORM_SCENES_PER_CHAPTER = 4
LONG_FORM_SCENE_COUNT = LONG_FORM_CHAPTER_COUNT * LONG_FORM_SCENES_PER_CHAPTER
LONG_FORM_MIN_WORDS = 1100
LONG_FORM_MAX_WORDS = 1400
LONG_FORM_MIN_DURATION_SECONDS = 6 * 60
LONG_FORM_MAX_DURATION_SECONDS = 8 * 60
GEMINI_SCRIPT_MAX_ATTEMPTS = 2
GEMINI_SCRIPT_TIMEOUT = (10, 45)
GEMINI_SCRIPT_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
SCENE_TYPE_FROM_VISUAL_TYPE = {
    "hook": "hook",
    "comparison": "comparison",
    "flow": "diagram",
    "chart": "stat",
    "network": "diagram",
    "closing": "visual",
}


def create_visual_palette(topic: str, visual_seed: int | None = None) -> list[str]:
    palette_source = topic.casefold()
    if visual_seed is not None:
        palette_source = f"{palette_source}:{visual_seed}"
    digest = hashlib.sha256(palette_source.encode("utf-8")).digest()
    hue = int.from_bytes(digest[:2], "big") / 65536
    offsets = (0, 0.11, 0.48, 0.69)
    lightness = (0.68, 0.74, 0.7, 0.76)
    return [
        "#{:02x}{:02x}{:02x}".format(
            *(round(channel * 255) for channel in colorsys.hls_to_rgb((hue + offset) % 1, level, 0.78))
        )
        for offset, level in zip(offsets, lightness)
    ]


DEFAULT_VOICE = "Sadaltager"
FALLBACK_EDGE_VOICE = "en-IN-PrabhatNeural"
DEFAULT_SPEECH_RATE = "+15%"
DEFAULT_SPEECH_PITCH = "+2Hz"
DEFAULT_GEMINI_TTS_MODELS = (
    "gemini-3.1-flash-tts-preview",
    "gemini-3.8-flash-lite-tts",
)
DEFAULT_GEMINI_TTS_VOICES = ("Sadaltager", "Algieba", "Zubenelgenubi")
GEMINI_CONTENT_TTS_MODELS = {"gemini-3.1-flash-tts-preview"}
GEMINI_INTERACTIONS_TTS_MODELS = {
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
}


def mask_key(key: str) -> str:
    if not key:
        return "***"
    clean = key.strip()
    return f"...{clean[-4:]}" if len(clean) >= 4 else "***"


def get_gemini_api_keys(api_key: str | None = None) -> list[str]:
    keys: list[str] = []
    if api_key and api_key.strip():
        for item in re.split(r"[,;\n]+", api_key.strip()):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)
    keys_env = os.getenv("GEMINI_API_KEYS", "")
    if keys_env:
        for item in re.split(r"[,;\n]+", keys_env):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)
    single_env = os.getenv("GEMINI_API_KEY", "")
    if single_env and single_env.strip():
        for item in re.split(r"[,;\n]+", single_env.strip()):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)
    return keys



ELEVENLABS_DEFAULT_VOICE = "JBFqnCBsd6RMkjVDRZzb"
ELEVENLABS_FALLBACK_FREE_VOICE = "EXAVITQu4vr4xnSDxMaL"
ELEVENLABS_TELUGU_MODELS = {
    "eleven_v4_turbo",
    "eleven_v4",
    "eleven_v3_conversational",
    "eleven_v3",
}
ELEVENLABS_DEFAULT_MODEL = "eleven_v4_turbo"
EDGE_TELUGU_VOICE = "te-IN-MohanNeural"


def get_elevenlabs_api_keys(api_key: str | None = None) -> list[str]:
    keys: list[str] = []
    if api_key and api_key.strip():
        keys.append(api_key.strip())
    pool_env = os.getenv("ELEVENLABS_API_KEYS")
    if pool_env:
        for item in re.split(r"[,;\n]+", pool_env.strip()):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)
    single_env = os.getenv("ELEVENLABS_API_KEY")
    if single_env:
        for item in re.split(r"[,;\n]+", single_env.strip()):
            item = item.strip()
            if item and item not in keys:
                keys.append(item)
    return keys


def is_elevenlabs_voice(voice_name: str | None) -> bool:
    if not voice_name:
        return False
    clean = voice_name.strip()
    if clean.lower().startswith(("eleven:", "elevenlabs:")):
        return True
    if clean in {
        ELEVENLABS_DEFAULT_VOICE,
        ELEVENLABS_FALLBACK_FREE_VOICE,
        "XbJsWNHKtG2BgaDeeCX3",
        "pNInz6obpgDQGcFmaJgB",
        "elevenlabs",
    }:
        return True
    return bool(re.match(r"^[A-Za-z0-9]{18,24}$", clean))


def is_pocket_tts_voice(voice_name: str | None) -> bool:
    if not voice_name:
        return False
    clean = voice_name.strip().lower()
    return clean == "pocket" or clean.startswith("pocket:")


def parse_pocket_tts_voice_id(voice_name: str | None) -> str:
    """Parse 'pocket[:<voice_id>]' into a vault voice ID (default 'v1')."""
    if not voice_name:
        return os.getenv("POCKET_TTS_VOICE_ID", "v1").strip() or "v1"
    clean = voice_name.strip()
    if clean.lower() == "pocket" or not clean.lower().startswith("pocket:"):
        return os.getenv("POCKET_TTS_VOICE_ID", "v1").strip() or "v1"
    voice_id = clean[len("pocket:") :].strip()
    return voice_id or os.getenv("POCKET_TTS_VOICE_ID", "v1").strip() or "v1"


def generate_pocket_tts_speech(text: str, output_path: Path, voice_id: str) -> Path:
    """Load services/pocket-tts-client/tts_client.py and synthesize Telugu WAV."""
    import importlib.util

    client_path = Path(__file__).resolve().parents[2] / "services" / "pocket-tts-client" / "tts_client.py"
    if not client_path.is_file():
        raise FileNotFoundError(f"Pocket TTS client not found at {client_path}")
    spec = importlib.util.spec_from_file_location("pocket_tts_client", client_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load Pocket TTS client from {client_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.generate_telugu_tts(text=text, output_path=output_path, voice_id=voice_id)


def is_omnivoice_voice(voice_name: str | None) -> bool:
    if not voice_name:
        return False
    clean = voice_name.strip().lower()
    return clean == "omnivoice" or clean.startswith("omnivoice:")


def parse_omnivoice_spec(voice_name: str | None) -> tuple[str | None, str | None]:
    """Parse 'omnivoice[:<voice_id>|instruct:<prompt>]' into (voice_id, instruct)."""
    if not voice_name:
        return None, None
    clean = voice_name.strip()
    lower = clean.lower()
    if lower == "omnivoice":
        return None, None
    if not lower.startswith("omnivoice:"):
        return None, None
    rest = clean[len("omnivoice:") :].strip()
    if rest.lower().startswith("instruct:"):
        return None, rest[len("instruct:") :].strip() or None
    return rest or None, None


def is_gemini_voice(voice_name: str | None) -> bool:
    if (
        not voice_name
        or is_elevenlabs_voice(voice_name)
        or is_omnivoice_voice(voice_name)
        or is_pocket_tts_voice(voice_name)
    ):
        return False
    clean = voice_name.strip()
    if clean in DEFAULT_GEMINI_TTS_VOICES or clean in {"Sadaltager", "Algieba", "Zubenelgenubi"}:
        return True
    return not (clean.startswith("en-") or clean.startswith("te-") or "-" in clean)
FALLBACK_SCRIPT = [
    {
        "title": "Stop picking the wrong message broker.",
        "narration": "Stop picking the wrong message broker! Kafka and RabbitMQ solve completely different problems.",
        "hookText": "STOP PICKING WRONG",
        "visualCue": "A glowing dual-pipeline split between event logs and queue brokers.",
        "visualType": "hook",
        "sceneType": "hook",
        "keywords": ["wrong broker", "Kafka", "RabbitMQ"],
        "labels": ["Kafka Log", "RabbitMQ Broker", "Architecture"],
    },
    {
        "title": "Log vs Smart Broker",
        "narration": "Kafka is an append-only distributed event log. RabbitMQ is a smart message broker.",
        "visualType": "comparison",
        "sceneType": "comparison",
        "keywords": ["event log", "message broker"],
        "labels": ["Kafka Log", "RabbitMQ Broker"],
        "visualData": {
            "leftTitle": "Kafka (Log)",
            "leftPoints": ["Append-only commit log", "High streaming throughput"],
            "rightTitle": "RabbitMQ (Broker)",
            "rightPoints": ["Smart queue routing", "Exchange to queue bindings"],
        },
    },
    {
        "title": "Throughput Scale",
        "narration": "Kafka easily handles millions of events per second with persistent replay.",
        "visualType": "chart",
        "sceneType": "stat",
        "keywords": ["millions of events", "replay"],
        "labels": ["Throughput", "Messages/sec"],
        "values": [99],
        "visualData": {
            "value": "1,000,000+",
            "label": "Events Per Second",
            "subtext": "Zero-copy streaming pipeline",
        },
    },
    {
        "title": "Flexible Routing",
        "narration": "RabbitMQ excels at complex priority queues, fanouts, and direct topic exchanges.",
        "visualType": "flow",
        "sceneType": "diagram",
        "keywords": ["priority queues", "exchanges"],
        "labels": ["Direct Exchange", "Orders Queue", "Notify Queue"],
        "visualData": {
            "nodes": [
                {"id": "ex", "label": "Direct Exchange"},
                {"id": "q1", "label": "Orders Queue"},
                {"id": "q2", "label": "Notify Queue"},
            ],
            "edges": [
                {"from": "ex", "to": "q1", "label": "route"},
                {"from": "ex", "to": "q2", "label": "fanout"},
            ],
        },
    },
    {
        "title": "Message Retention",
        "narration": "Kafka preserves messages for days or years. Consumers track their own offsets.",
        "visualType": "network",
        "sceneType": "isometric-circuit",
        "keywords": ["preserves messages", "offsets"],
        "labels": ["Distributed Log", "Partition 0", "Partition 1"],
        "visualData": {
            "coreLabel": "Distributed Cluster",
            "components": [
                {"id": "p1", "name": "Partition 0", "status": "RETAINED"},
                {"id": "p2", "name": "Partition 1", "status": "RETAINED"},
            ],
            "dataFlowText": "Durable commit log on disk",
        },
    },
    {
        "title": "Delivery Guarantees",
        "narration": "RabbitMQ deletes messages after consumer acknowledgment, keeping memory lean.",
        "visualType": "flow",
        "sceneType": "code-terminal",
        "keywords": ["acknowledgment", "memory lean"],
        "labels": ["ACK", "Queue"],
        "visualData": {
            "filename": "worker.py",
            "language": "python",
            "code": "channel.basic_ack(delivery_tag=method.delivery_tag)",
            "command": "rabbitmqctl list_queues name messages_ready",
            "output": "tasks_queue: 0 messages ready",
            "memoryDump": [{"address": "0x7F00", "hex": "ACK_SUCCESS", "desc": "DELIVERY_OK"}],
        },
    },
    {
        "title": "Latency Comparison",
        "narration": "RabbitMQ delivers sub-millisecond latency for urgent point-to-point delivery.",
        "visualType": "chart",
        "sceneType": "stat",
        "keywords": ["sub-millisecond", "urgent delivery"],
        "labels": ["Latency", "Urgent"],
        "values": [95],
        "visualData": {
            "value": "< 1ms",
            "label": "End-to-End Latency",
            "subtext": "Instant push delivery model",
        },
    },
    {
        "title": "When to choose Kafka",
        "narration": "Choose Kafka for analytics pipelines, stream processing, and event sourcing systems.",
        "visualType": "network",
        "sceneType": "neural-synapse",
        "keywords": ["analytics pipelines", "event sourcing"],
        "labels": ["Stream", "Analytics"],
        "visualData": {
            "title": "Kafka Streaming",
            "architecture": "Event Stream Processing",
            "activeEquation": "λ(event) = fold(history) + state",
            "metrics": [{"label": "Partitions", "value": "128"}, {"label": "Latency", "value": "5ms"}],
        },
    },
    {
        "title": "When to choose RabbitMQ",
        "narration": "Choose RabbitMQ for transactional microservices, background jobs, and complex routing.",
        "visualType": "comparison",
        "sceneType": "comparison",
        "keywords": ["transactional", "background jobs"],
        "labels": ["RabbitMQ", "Workloads"],
        "visualData": {
            "leftTitle": "Background Jobs",
            "leftPoints": ["Worker queues", "Retry logic"],
            "rightTitle": "Routing Needs",
            "rightPoints": ["Dead letter queues", "Priority order"],
        },
    },
    {
        "title": "Get the Free Cheat Sheet",
        "narration": "Comment CHEAT below for the full decision matrix, and never pick the wrong broker again!",
        "visualType": "closing",
        "sceneType": "visual",
        "keywords": ["CHEAT", "decision matrix", "wrong broker"],
        "labels": ["💬 Comment CHEAT", "📄 Architecture Guide", "🚀 Sent to DM"],
        "visualData": {
            "imageQuery": "modern server room glowing blue datacenter",
        },
    },
]


_ONES = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = (
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
)
_SCALES = (
    (1_000_000_000, "billion"),
    (1_000_000, "million"),
    (1_000, "thousand"),
)


def _int_to_english_words(n: int) -> str:
    if n < 0:
        return f"minus {_int_to_english_words(-n)}"
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, rem = divmod(n, 10)
        return _TENS[tens] if rem == 0 else f"{_TENS[tens]}-{_ONES[rem]}"
    if n < 1000:
        hundreds, rem = divmod(n, 100)
        head = f"{_ONES[hundreds]} hundred"
        return head if rem == 0 else f"{head} {_int_to_english_words(rem)}"
    for scale_val, scale_name in _SCALES:
        if n >= scale_val:
            major, rem = divmod(n, scale_val)
            head = f"{_int_to_english_words(major)} {scale_name}"
            return head if rem == 0 else f"{head} {_int_to_english_words(rem)}"
    return str(n)


def _year_to_words(year: int) -> str:
    if 2000 <= year <= 2099:
        return _int_to_english_words(year)
    if 1900 <= year <= 1999:
        century, rem = divmod(year, 100)
        if rem == 0:
            return "nineteen hundred"
        if rem < 10:
            return f"nineteen oh-{_ONES[rem]}"
        return f"nineteen {_int_to_english_words(rem)}"
    return _int_to_english_words(year)


def normalize_narration_numbers(text: str) -> str:
    """Convert bare multi-digit numbers, years, and percentages into natural spoken words for TTS."""
    if not text:
        return text

    def _replace_pct(m: re.Match[str]) -> str:
        raw = m.group(1).replace(",", "")
        if "." in raw:
            whole, frac = raw.split(".", 1)
            frac_words = " ".join(_ONES[int(d)] for d in frac)
            return f"{_int_to_english_words(int(whole))} point {frac_words} percent"
        return f"{_int_to_english_words(int(raw))} percent"

    text = re.sub(r"(?<![a-zA-Z0-9_./-])(\d+(?:,\d{3})*(?:\.\d+)?)%", _replace_pct, text)

    def _replace_decimal(m: re.Match[str]) -> str:
        whole = int(m.group(1).replace(",", ""))
        frac_words = " ".join(_ONES[int(d)] for d in m.group(2))
        return f"{_int_to_english_words(whole)} point {frac_words}"

    text = re.sub(
        r"(?<![a-zA-Z0-9_./-])(\d+(?:,\d{3})*)\.(\d+)(?![a-zA-Z0-9_./-])",
        _replace_decimal,
        text,
    )

    def _replace_comma_int(m: re.Match[str]) -> str:
        val = int(m.group(0).replace(",", ""))
        return _int_to_english_words(val)

    text = re.sub(
        r"(?<![a-zA-Z0-9_./-])\d{1,3}(?:,\d{3})+(?![a-zA-Z0-9_./-])",
        _replace_comma_int,
        text,
    )

    def _replace_multi_int(m: re.Match[str]) -> str:
        val = int(m.group(1))
        if 1900 <= val <= 2099:
            return _year_to_words(val)
        return _int_to_english_words(val)

    text = re.sub(
        r"(?<![a-zA-Z0-9_./-])(\d{2,9})(?![a-zA-Z0-9_./-])",
        _replace_multi_int,
        text,
    )
    return text


def select_gemini_tts_voice(voice_override: str | None, voices: tuple[str, ...]) -> str:
    if voice_override:
        return voice_override
    available_voices = tuple(voice.strip() for voice in voices if voice.strip())
    if not available_voices:
        raise ValueError("At least one Gemini TTS voice must be configured")
    return random.choice(available_voices)


def create_visual_seed(topic: str, scenes: list[dict[str, Any]] | None = None) -> int:
    seed_source = topic.casefold()
    if scenes:
        content = "\n".join(
            f"{scene['title']}:{scene['narration']}" for scene in scenes
        ).casefold()
        seed_source = f"{seed_source}:{content}"
    return int.from_bytes(hashlib.sha256(seed_source.encode("utf-8")).digest()[:4], "big")


def ffmpeg_path(project_dir: Path) -> str:
    candidates = [
        project_dir / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
        project_dir.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
        Path(__file__).resolve().parent.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return "ffmpeg"


def ffprobe_path(project_dir: Path) -> str:
    candidates = [
        project_dir / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffprobe.exe",
        project_dir.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffprobe.exe",
        Path(__file__).resolve().parent.parent / "remotion-project" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffprobe.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return "ffprobe"


def get_audio_duration_seconds(audio_path: Path, project_dir: Path) -> float:
    result = subprocess.run(
        [
            ffprobe_path(project_dir),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = float(result.stdout.strip())
    if duration <= 0:
        raise ValueError(f"Audio file has invalid duration: {audio_path}")
    return duration


def _short_text(value: Any, default: str, limit: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        return default[:limit]
    return value.strip()[:limit]


def normalize_visual_data(
    scene_type: str,
    value: Any,
    *,
    title: str,
    narration: str,
    labels: list[str],
    values: list[int],
    hook_text: str,
    visual_cue: str,
) -> dict[str, Any]:
    data = value if isinstance(value, dict) else {}
    if scene_type == "comparison":
        left_title = _short_text(data.get("leftTitle"), labels[0] if labels else "Option A", 60)
        right_title = _short_text(data.get("rightTitle"), labels[1] if len(labels) > 1 else "Option B", 60)
        left_points = data.get("leftPoints")
        right_points = data.get("rightPoints")
        if not isinstance(left_points, list) or not all(isinstance(item, str) for item in left_points):
            left_points = labels[2:3] or ["First approach"]
        if not isinstance(right_points, list) or not all(isinstance(item, str) for item in right_points):
            right_points = labels[3:4] or ["Alternative approach"]
        left_points = [item.strip()[:90] for item in left_points if item.strip()][:4]
        right_points = [item.strip()[:90] for item in right_points if item.strip()][:4]
        if not left_points:
            left_points = labels[2:3] or ["First approach"]
        if not right_points:
            right_points = labels[3:4] or ["Alternative approach"]
        return {
            "leftTitle": left_title,
            "leftPoints": left_points,
            "rightTitle": right_title,
            "rightPoints": right_points,
        }
    if scene_type == "code":
        language = _short_text(data.get("language"), "text", 24)
        code = _short_text(data.get("code"), f"// {title}\n{narration}", 1800)
        line_count = max(1, len(code.splitlines()))
        highlights = data.get("highlightLines", [])
        if not isinstance(highlights, list):
            highlights = []
        highlight_lines = sorted(
            {
                int(line)
                for line in highlights
                if isinstance(line, int) and not isinstance(line, bool) and 1 <= line <= line_count
            }
        )[:8]
        if not highlight_lines:
            highlight_lines = [1]
        code_result: dict[str, Any] = {"language": language, "code": code, "highlightLines": highlight_lines}
        fatal_line = data.get("fatalLine")
        if isinstance(fatal_line, int) and not isinstance(fatal_line, bool) and 1 <= fatal_line <= line_count:
            code_result["fatalLine"] = fatal_line
        if isinstance(data.get("errorBadge"), str) and data["errorBadge"].strip():
            code_result["errorBadge"] = data["errorBadge"].strip()[:48]
        return code_result
    if scene_type == "stat":
        stat_value = data.get("value")
        if isinstance(stat_value, (int, float)) and not isinstance(stat_value, bool):
            stat_value = str(stat_value)
        default_value = str(values[0]) if values else "01"
        result = {
            "value": _short_text(stat_value, default_value, 40),
            "label": _short_text(data.get("label"), title, 90),
        }
        if isinstance(data.get("subtext"), str) and data["subtext"].strip():
            result["subtext"] = data["subtext"].strip()[:140]
        return result
    if scene_type == "diagram":
        raw_nodes = data.get("nodes", [])
        nodes: list[dict[str, str]] = []
        used_ids: set[str] = set()
        if isinstance(raw_nodes, list):
            for index, node in enumerate(raw_nodes[:8]):
                if not isinstance(node, dict):
                    continue
                node_id = _short_text(node.get("id"), f"node-{index + 1}", 32)
                node_id = re.sub(r"[^a-zA-Z0-9_-]", "-", node_id)
                if node_id in used_ids:
                    node_id = f"{node_id[:24]}-{index + 1}"
                used_ids.add(node_id)
                nodes.append({"id": node_id, "label": _short_text(node.get("label"), node_id, 48)})
        if not nodes:
            nodes = [
                {"id": f"node-{index + 1}", "label": label}
                for index, label in enumerate(labels[:6])
            ]
        node_ids = {node["id"] for node in nodes}
        raw_edges = data.get("edges", [])
        edges: list[dict[str, str]] = []
        if isinstance(raw_edges, list):
            for edge in raw_edges[:12]:
                if not isinstance(edge, dict):
                    continue
                source = edge.get("from")
                target = edge.get("to")
                if not isinstance(source, str) or not isinstance(target, str):
                    continue
                if source not in node_ids or target not in node_ids or source == target:
                    continue
                normalized_edge = {"from": source, "to": target}
                if isinstance(edge.get("label"), str) and edge["label"].strip():
                    normalized_edge["label"] = edge["label"].strip()[:48]
                edges.append(normalized_edge)
        if not edges and len(nodes) > 1:
            edges = [
                {"from": nodes[index]["id"], "to": nodes[index + 1]["id"]}
                for index in range(len(nodes) - 1)
            ]
        return {"nodes": nodes, "edges": edges}

    if scene_type == "3d-hologram":
        model_type = data.get("modelType")
        if model_type not in ("microchip", "globe", "cube"):
            lower_text = f"{title} {narration}".lower()
            if any(w in lower_text for w in ("globe", "satellite", "earth", "world", "ocean", "cable", "telecom")):
                model_type = "globe"
            elif any(w in lower_text for w in ("quantum", "crypto", "security", "hash", "cube", "block")):
                model_type = "cube"
            else:
                model_type = "microchip"
        badge = _short_text(data.get("badge"), labels[0] if labels else "3D Real-Time Render", 40)
        raw_specs = data.get("specs", [])
        specs = []
        if isinstance(raw_specs, list):
            for s in raw_specs[:3]:
                if isinstance(s, dict) and "label" in s and "value" in s:
                    specs.append({"label": str(s["label"])[:30], "value": str(s["value"])[:30]})
        if not specs:
            specs = [
                {"label": labels[i] if i < len(labels) else f"Spec {i+1}", "value": f"{values[i]}nm" if i < len(values) else "3nm Node"}
                for i in range(min(3, max(1, len(labels))))
            ]
        return {"modelType": model_type, "title": title, "badge": badge, "specs": specs}

    if scene_type == "isometric-circuit":
        core_label = _short_text(data.get("coreLabel"), labels[0] if labels else "Core Silicon", 40)
        raw_comps = data.get("components", [])
        comps = []
        used_comp_ids = set()
        if isinstance(raw_comps, list):
            for idx, c in enumerate(raw_comps[:4]):
                if isinstance(c, dict) and "name" in c:
                    cid = str(c.get("id") or f"comp-{idx}")
                    if cid in used_comp_ids:
                        cid = f"{cid}-{idx}"
                    used_comp_ids.add(cid)
                    comps.append({"id": cid, "name": str(c["name"])[:30], "status": str(c.get("status", "ACTIVE"))[:12]})
        if not comps:
            comps = [{"id": f"comp-{i}", "name": labels[i], "status": "ACTIVE"} for i in range(min(4, len(labels)))]
        flow_text = _short_text(data.get("dataFlowText"), narration[:70], 90)
        return {"title": title, "coreLabel": core_label, "components": comps, "dataFlowText": flow_text}

    if scene_type == "neural-synapse":
        architecture = _short_text(data.get("architecture"), labels[0] if labels else "Deep Neural Net", 60)
        equation = _short_text(data.get("activeEquation"), "Attention(Q,K,V) = softmax(Q·Kᵀ / √d) · V", 80)
        raw_metrics = data.get("metrics", [])
        metrics = []
        if isinstance(raw_metrics, list):
            for m in raw_metrics[:3]:
                if isinstance(m, dict) and "label" in m and "value" in m:
                    metrics.append({"label": str(m["label"])[:30], "value": str(m["value"])[:30]})
        if not metrics:
            metrics = [{"label": labels[i] if i < len(labels) else f"Param {i+1}", "value": f"{values[i]}B" if i < len(values) else "1.8T"} for i in range(min(3, max(1, len(labels))))]
        return {"title": title, "architecture": architecture, "activeEquation": equation, "metrics": metrics}

    if scene_type == "code-terminal":
        filename = _short_text(data.get("filename"), "system_exploit.py", 40)
        lang = _short_text(data.get("language"), "python", 20)
        code = _short_text(data.get("code"), narration[:240], 600)
        cmd = _short_text(data.get("command"), "execute_pipeline --profile production", 60)
        output = _short_text(data.get("output"), "STATUS 200 OK", 40)
        raw_mem = data.get("memoryDump", [])
        mem = []
        if isinstance(raw_mem, list):
            for item in raw_mem[:4]:
                if isinstance(item, dict) and "address" in item:
                    mem.append({"address": str(item["address"])[:20], "hex": str(item.get("hex", "0x00"))[:20], "desc": str(item.get("desc", "VAL"))[:20]})
        if not mem:
            mem = [
                {"address": "0x7FFF0010", "hex": "0x4A6F686E", "desc": "ALLOC_OK"},
                {"address": "0x7FFF0018", "hex": "0xDEADBEEF", "desc": "CANARY_HASH"},
                {"address": "0x7FFF0020", "hex": "0x00000001", "desc": "CORE_MUTEX"},
            ]
        return {"filename": filename, "language": lang, "code": code, "command": cmd, "output": output, "memoryDump": mem}

    if scene_type == "dynamic":
        comp_id = _short_text(data.get("componentId"), "", 40)
        if comp_id:
            return {
                "componentId": comp_id,
                "title": title,
                "fallbackType": data.get("fallbackType", "diagram"),
                "fallbackData": data.get("fallbackData", {}),
            }

    raw_query = data.get("imageQuery")
    if not isinstance(raw_query, str) or not raw_query.strip():
        if any(w in title.lower() for w in ("cheat sheet", "cheat-sheet", "comment below")):
            raw_query = f"{title} modern technology"
        elif hook_text or visual_cue:
            raw_query = " ".join(part for part in (hook_text, visual_cue, title, narration) if part)
        else:
            # Avoid copying the entire narration text into image search queries for non-hook scenes
            raw_query = " ".join([title, *(label for label in labels[:2] if label.casefold() != title.casefold())])
    image_query = _short_text(raw_query, "technology architecture", 180)
    return {"imageQuery": image_query}


def normalize_scene(scene: dict[str, Any], index: int) -> dict[str, Any]:
    title = scene.get("title")
    narration = scene.get("narration")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"Scene {index + 1} has no title")
    if not isinstance(narration, str) or not narration.strip():
        raise ValueError(f"Scene {index + 1} has no narration")

    labels = scene.get("labels", scene.get("bullets", []))
    if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
        raise ValueError(f"Scene {index + 1} labels must be an array of strings")
    labels = [label.strip()[:48] for label in labels if label.strip()][:4]
    if not labels:
        labels = [title.strip()[:48]]

    values = scene.get("values", [])
    if not isinstance(values, list):
        values = []
    numeric_values = [max(1, min(100, int(value))) for value in values if isinstance(value, (int, float))]
    visual_type = scene.get("visualType", "comparison")
    if not isinstance(visual_type, str) or visual_type not in VISUAL_TYPES:
        visual_type = "comparison"
    if index == 0:
        visual_type = "hook"
    elif visual_type == "hook":
        visual_type = "comparison"
    scene_type = scene.get("sceneType")
    if not isinstance(scene_type, str) or scene_type not in SCENE_TYPES:
        scene_type = SCENE_TYPE_FROM_VISUAL_TYPE.get(visual_type, "visual")
    if index == 0:
        scene_type = "hook"
    elif scene_type == "hook":
        scene_type = "visual"
    hook_text = scene.get("hookText", "")
    visual_cue = scene.get("visualCue", "")
    motion = scene.get("motion")
    if not isinstance(motion, str) or motion not in SCENE_MOTIONS:
        motion = sorted(SCENE_MOTIONS)[index % len(SCENE_MOTIONS)]
    effect = scene.get("effect")
    if not isinstance(effect, str) or effect not in SCENE_EFFECTS:
        effect = sorted(SCENE_EFFECTS)[index % len(SCENE_EFFECTS)]
    raw_keywords = scene.get("keywords")
    if isinstance(raw_keywords, list):
        cleaned_keywords = [str(k).strip()[:32] for k in raw_keywords if isinstance(k, str) and k.strip()]
    else:
        cleaned_keywords = []
    if not cleaned_keywords:
        words = [w.strip(".,!?:;\"'()[]{}") for w in (title + " " + narration).split() if len(w) > 4]
        cleaned_keywords = words[:2] if words else [title[:20]]
    normalized = {
        "title": title.strip()[:90],
        "narration": normalize_narration_numbers(narration.strip()),
        "visualType": visual_type,
        "sceneType": scene_type,
        "keywords": cleaned_keywords[:3],
        "labels": labels,
        "values": numeric_values[:4],
        "hookText": hook_text.strip()[:42] if isinstance(hook_text, str) else "",
        "visualCue": visual_cue.strip()[:140] if isinstance(visual_cue, str) else "",
        "motion": motion,
        "effect": effect,
    }
    chapter_number = scene.get("chapterNumber")
    if isinstance(chapter_number, int) and not isinstance(chapter_number, bool):
        normalized["chapterNumber"] = chapter_number
    chapter_title = scene.get("chapterTitle")
    if isinstance(chapter_title, str) and chapter_title.strip():
        normalized["chapterTitle"] = chapter_title.strip()[:64]
    overlay_text = scene.get("overlayText")
    if isinstance(overlay_text, str) and overlay_text.strip():
        normalized["overlayText"] = overlay_text.strip()[:72]
    caption_narration = scene.get("captionNarration")
    if isinstance(caption_narration, str) and caption_narration.strip():
        normalized["captionNarration"] = normalize_narration_numbers(caption_narration.strip())
    normalized["visualData"] = normalize_visual_data(
        scene_type,
        scene.get("visualData"),
        title=normalized["title"],
        narration=normalized["narration"],
        labels=labels,
        values=numeric_values[:4],
        hook_text=normalized["hookText"],
        visual_cue=normalized["visualCue"],
    )
    visual_data = normalized["visualData"]
    image_query = scene.get("imageQuery")
    if not isinstance(image_query, str) or not image_query.strip():
        image_query = visual_data.get("imageQuery")
    fallback_image_query = " ".join(
        [
            normalized["title"],
            *(
                label
                for label in labels[:2]
                if label.casefold() != normalized["title"].casefold()
            ),
        ]
    )
    # Sanitize imageQuery if it accidentally duplicated the narration text in non-hook scenes
    if index > 0 and isinstance(image_query, str) and narration and (image_query.strip() == narration.strip() or len(image_query.split()) > 16):
        image_query = fallback_image_query
    normalized["imageQuery"] = _short_text(
        image_query,
        fallback_image_query,
        180,
    )
    return normalized


def validate_video_mode(video_mode: str, aspect_ratio: str) -> None:
    if video_mode not in VIDEO_MODES:
        raise ValueError(f"Unsupported video mode {video_mode!r}; expected 'short' or 'long'")
    if video_mode == "long" and aspect_ratio != "16:9":
        raise ValueError("Long-form videos require the 16:9 landscape aspect ratio")


def normalize_long_form_overlay_text(scenes: list[dict[str, Any]]) -> None:
    for scene in scenes:
        overlay_text = scene.get("overlayText")
        if not isinstance(overlay_text, str) or not overlay_text.strip():
            overlay_text = scene["title"]
        scene["overlayText"] = " ".join(overlay_text.split()[:7])[:72]


def validate_long_form_scenes(scenes: list[dict[str, Any]]) -> None:
    if len(scenes) != LONG_FORM_SCENE_COUNT:
        raise ValueError(
            f"Long-form scripts must contain exactly {LONG_FORM_SCENE_COUNT} visual beats"
        )
    word_count = sum(len(scene["narration"].split()) for scene in scenes)
    if not LONG_FORM_MIN_WORDS <= word_count <= LONG_FORM_MAX_WORDS:
        raise ValueError(
            f"Long-form narration must contain {LONG_FORM_MIN_WORDS}-"
            f"{LONG_FORM_MAX_WORDS} words; Gemini returned {word_count}"
        )
    for index, scene in enumerate(scenes):
        overlay_text = scene.get("overlayText")
        overlay_words = len(overlay_text.split()) if isinstance(overlay_text, str) else 0
        if not 1 <= overlay_words <= 7:
            raise ValueError(
                f"Long-form scene {index + 1} overlayText must contain 1-7 words"
            )

    seen_chapter_titles: set[str] = set()
    for chapter_index in range(LONG_FORM_CHAPTER_COUNT):
        chapter_scenes = scenes[
            chapter_index * LONG_FORM_SCENES_PER_CHAPTER:
            (chapter_index + 1) * LONG_FORM_SCENES_PER_CHAPTER
        ]
        expected_number = chapter_index + 1
        chapter_titles = {scene.get("chapterTitle") for scene in chapter_scenes}
        chapter_title = next(iter(chapter_titles), None)
        if (
            any(scene.get("chapterNumber") != expected_number for scene in chapter_scenes)
            or len(chapter_titles) != 1
            or not isinstance(chapter_title, str)
            or not chapter_title.strip()
        ):
            raise ValueError(
                f"Long-form scenes {chapter_index * LONG_FORM_SCENES_PER_CHAPTER + 1}-"
                f"{(chapter_index + 1) * LONG_FORM_SCENES_PER_CHAPTER} must share "
                f"chapterNumber {expected_number} and one non-empty chapterTitle"
            )
        if chapter_title in seen_chapter_titles:
            raise ValueError("Long-form chapter titles must be distinct")
        seen_chapter_titles.add(chapter_title)


def validate_video_duration(
    duration_seconds: float,
    video_mode: str,
    narration_word_count: int | None = None,
) -> None:
    if video_mode == "long" and not (
        LONG_FORM_MIN_DURATION_SECONDS
        <= duration_seconds
        <= LONG_FORM_MAX_DURATION_SECONDS
    ):
        word_count_detail = (
            f" from {narration_word_count} spoken words"
            if narration_word_count is not None
            else ""
        )
        raise ValueError(
            "Long-form narration rendered to "
            f"{duration_seconds / 60:.2f} minutes{word_count_detail}; "
            "expected 6-8 minutes. "
            "Adjust the narration length or speech rate and try again."
        )


def scene_sfx_intent(
    scenes: list[dict[str, Any]],
    index: int,
    video_mode: str,
) -> str:
    if index == len(scenes) - 1:
        return "riser"
    scene = scenes[index]
    if video_mode == "long":
        if index == 0:
            return "pop"
        if scene.get("chapterNumber") != scenes[index - 1].get("chapterNumber"):
            return "whoosh"
        return "none"
    if scene["sceneType"] in {"hook", "stat"}:
        return "pop"
    return "whoosh"


def _validate_jpeg_response(response: requests.Response) -> bytes:
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "").lower()
    content = response.content
    if "image/" not in content_type or not content.startswith(b"\xff\xd8\xff"):
        raise ValueError("Image service did not return a JPEG image")
    if len(content) > 20 * 1024 * 1024:
        raise ValueError("Image service returned an image larger than 20 MB")
    return content


def _load_used_images(project_dir: Path) -> list[str]:
    used_file = project_dir / "generated" / "used_images.json"
    if used_file.is_file():
        try:
            data = json.loads(used_file.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(item) for item in data]
        except Exception:
            pass
    return []


def _record_used_image(project_dir: Path, image_id: str) -> None:
    used_file = project_dir / "generated" / "used_images.json"
    used_list = _load_used_images(project_dir)
    if str(image_id) not in used_list:
        used_list.append(str(image_id))
    used_file.parent.mkdir(parents=True, exist_ok=True)
    used_file.write_text(json.dumps(used_list[-500:], indent=2), encoding="utf-8")


def _save_scene_media(project_dir: Path, scene_index: int, media_data: bytes, ext: str = "jpg") -> str:
    relative_path = f"generated/scenes/scene_{scene_index + 1}.{ext}"
    media_path = project_dir / "public" / Path(relative_path)
    media_path.parent.mkdir(parents=True, exist_ok=True)
    media_path.write_bytes(media_data)
    return relative_path


def _save_scene_image(project_dir: Path, scene_index: int, image_data: bytes) -> str:
    return _save_scene_media(project_dir, scene_index, image_data, "jpg")


def fetch_scene_image(
    topic: str,
    scene: dict[str, Any],
    scene_index: int,
    project_dir: Path,
    aspect_ratio: str,
    prefer_video: bool = False,
) -> str | None:
    image_query = scene.get("imageQuery")
    if not isinstance(image_query, str) or not image_query.strip():
        visual_data = scene.get("visualData", {})
        image_query = visual_data.get("imageQuery") if isinstance(visual_data, dict) else None
    if not isinstance(image_query, str) or not image_query.strip():
        title = scene.get("title", "")
        image_query = f"{title} {topic}".strip() if title else None
    if not isinstance(image_query, str) or not image_query.strip():
        return None

    image_prompt = (
        f"Editorial cinematic photograph illustrating {topic}: {image_query}. "
        "Natural realistic lighting, clear central subject, no text, no watermark."
    )
    orientation = "portrait" if aspect_ratio == "9:16" else "landscape"
    used_images = _load_used_images(project_dir)
    pexels_api_key = os.getenv("PEXELS_API_KEY")

    # 1. Pexels Videos API (when prefer_video is enabled)
    if prefer_video and pexels_api_key:
        try:
            video_search_resp = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": pexels_api_key},
                params={
                    "query": image_query,
                    "orientation": orientation,
                    "per_page": 15,
                },
                timeout=20,
            )
            video_search_resp.raise_for_status()
            v_data = video_search_resp.json()
            videos = v_data.get("videos", []) if isinstance(v_data, dict) else []
            if isinstance(videos, list) and videos:
                available_videos = [v for v in videos if isinstance(v, dict) and str(v.get("id")) not in used_images]
                chosen_video = available_videos[0] if available_videos else videos[0]
                if isinstance(chosen_video.get("id"), (int, str)):
                    _record_used_image(project_dir, str(chosen_video["id"]))

                video_files = chosen_video.get("video_files", [])
                if isinstance(video_files, list) and video_files:
                    if orientation == "portrait":
                        candidates = [
                            f
                            for f in video_files
                            if isinstance(f, dict)
                            and f.get("file_type") == "video/mp4"
                            and (f.get("width") or 0) <= (f.get("height") or 1)
                        ]
                        if not candidates:
                            candidates = [
                                f
                                for f in video_files
                                if isinstance(f, dict) and f.get("file_type") == "video/mp4"
                            ]
                        candidates.sort(key=lambda f: abs((f.get("height") or 0) - 1280))
                    else:
                        candidates = [
                            f
                            for f in video_files
                            if isinstance(f, dict)
                            and f.get("file_type") == "video/mp4"
                            and (f.get("width") or 1) >= (f.get("height") or 0)
                        ]
                        if not candidates:
                            candidates = [
                                f
                                for f in video_files
                                if isinstance(f, dict) and f.get("file_type") == "video/mp4"
                            ]
                        candidates.sort(key=lambda f: abs((f.get("width") or 0) - 1920))

                    for candidate in candidates:
                        vlink = candidate.get("link")
                        if isinstance(vlink, str) and vlink.startswith("https://"):
                            try:
                                video_dl = requests.get(vlink, timeout=(15, 60))
                                if video_dl.ok and len(video_dl.content) > 50000:
                                    return _save_scene_media(
                                        project_dir, scene_index, video_dl.content, "mp4"
                                    )
                            except Exception as dl_err:
                                print(f"Pexels video candidate download failed ({dl_err}); trying next...")
        except Exception as v_err:
            print(f"Pexels video search failed for scene {scene_index + 1}; falling back to photo search: {v_err}")

    # 2. Pexels Photos API (fallback or when prefer_video=False)
    if pexels_api_key:
        try:
            search_response = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": pexels_api_key},
                params={
                    "query": image_query,
                    "orientation": orientation,
                    "per_page": 15,
                },
                timeout=20,
            )
            search_response.raise_for_status()
            search_data = search_response.json()
            photos = search_data.get("photos", []) if isinstance(search_data, dict) else []
            if not isinstance(photos, list) or not photos:
                raise ValueError("Pexels returned no matching photos")
            # Avoid repeating previously used images
            available_photos = [p for p in photos if isinstance(p, dict) and str(p.get("id")) not in used_images]
            photo = available_photos[0] if available_photos else photos[0]
            if isinstance(photo.get("id"), (int, str)):
                _record_used_image(project_dir, str(photo["id"]))

            src = photo.get("src", {}) if isinstance(photo, dict) else {}
            image_url = src.get("large2x") or src.get("large") if isinstance(src, dict) else None
            if not isinstance(image_url, str) or not image_url.startswith("https://"):
                raise ValueError("Pexels photo did not contain a valid HTTPS image URL")
            image_response = requests.get(image_url, timeout=(15, 45))
            image_data = _validate_jpeg_response(image_response)
        except (requests.RequestException, ValueError, KeyError) as error:
            print(f"Pexels image search failed for scene {scene_index + 1}; trying Pollinations: {error}")
        else:
            return _save_scene_image(project_dir, scene_index, image_data)

    # 3. Pollinations AI Fallback
    width, height = (1080, 1920) if orientation == "portrait" else (1920, 1080)
    pollinations_url = (
        "https://image.pollinations.ai/prompt/"
        f"{requests.utils.quote(image_prompt, safe='')}"
    )
    try:
        image_response = requests.get(
            pollinations_url,
            params={"width": width, "height": height, "nologo": "true"},
            timeout=(15, 90),
        )
        image_data = _validate_jpeg_response(image_response)
    except (requests.RequestException, ValueError) as error:
        print(
            f"No contextual image available for scene {scene_index + 1}; "
            f"using the procedural theme background: {error}"
        )
        return None
    return _save_scene_image(project_dir, scene_index, image_data)


def add_scene_images(
    topic: str,
    scenes: list[dict[str, Any]],
    project_dir: Path,
    aspect_ratio: str,
    video_mode: str,
    b_roll: str = "all",
    prefer_video: bool = True,
) -> int:
    scenes_public_dir = project_dir / "public" / "generated" / "scenes"
    scenes_public_dir.mkdir(parents=True, exist_ok=True)
    for index in range(len(scenes)):
        for f in scenes_public_dir.glob(f"scene_{index + 1}.*"):
            f.unlink(missing_ok=True)

    if video_mode == "short":
        if b_roll == "all":
            target_indices = set(range(len(scenes)))
        elif b_roll == "alternating":
            target_indices = {i for i in range(len(scenes)) if i % 2 == 0 or i == len(scenes) - 1}
        else:  # "hook-cta"
            target_indices = {0, len(scenes) - 1}

        for idx in range(len(scenes)):
            if idx in target_indices:
                image_path = fetch_scene_image(
                    topic,
                    scenes[idx],
                    idx,
                    project_dir,
                    aspect_ratio,
                    prefer_video=prefer_video,
                )
                if image_path:
                    scenes[idx]["imagePath"] = image_path
            else:
                scenes[idx]["imagePath"] = None
        return len({scene["imagePath"] for scene in scenes if scene.get("imagePath")})

    scenes_per_image = LONG_FORM_SCENES_PER_CHAPTER
    for group_start in range(0, len(scenes), scenes_per_image):
        image_path = fetch_scene_image(
            topic,
            scenes[group_start],
            group_start,
            project_dir,
            aspect_ratio,
            prefer_video=prefer_video,
        )
        for scene in scenes[group_start:group_start + scenes_per_image]:
            scene["imageQuery"] = scenes[group_start]["imageQuery"]
            if image_path:
                scene["imagePath"] = image_path

    return len({scene["imagePath"] for scene in scenes if scene.get("imagePath")})


def generate_procedural_sfx(kind: str, output_path: Path, seed: int) -> None:
    if kind not in {"whoosh", "pop", "riser"}:
        raise ValueError(f"Unsupported procedural sound effect: {kind}")
    sample_rate = 48000
    duration = 0.42 if kind != "riser" else 0.72
    sample_count = int(sample_rate * duration)
    noise = random.Random(f"{seed}:{kind}")

    raw_samples = []
    # Generate layered audio signals
    for sample_index in range(sample_count):
        progress = sample_index / sample_count
        time_seconds = sample_index / sample_rate
        if kind == "pop":
            # Layer 1: Pitched punch sine with rapid exponential pitch decay
            pitch = 95.0 + 260.0 * math.exp(-progress * 28.0)
            env1 = math.exp(-progress * 14.0)
            sig1 = math.sin(2 * math.pi * pitch * time_seconds) * env1 * 0.75
            # Layer 2: High-frequency transient click
            click_env = math.exp(-progress * 90.0)
            sig2 = (noise.random() * 2 - 1) * click_env * 0.25
            # Layer 3: Warm resonance body
            sig3 = math.sin(2 * math.pi * 130.0 * time_seconds) * math.exp(-progress * 8.0) * 0.2
            signal = sig1 + sig2 + sig3
        elif kind == "riser":
            # Layer 1: Harmonic detuned saws/sines rising exponentially
            pitch = 140.0 + 820.0 * (progress ** 2.2)
            env = progress ** 1.8
            sig1 = math.sin(2 * math.pi * pitch * time_seconds) * 0.55
            sig1 += math.sin(2 * math.pi * (pitch * 1.5) * time_seconds) * 0.22
            # Layer 2: High-pass noise opening up
            sig2 = (noise.random() * 2 - 1) * (progress ** 2.5) * 0.28
            # Layer 3: Sub swell
            sig3 = math.sin(2 * math.pi * (55.0 + 55.0 * progress) * time_seconds) * (progress ** 1.4) * 0.25
            signal = (sig1 + sig2 + sig3) * env
        else:  # whoosh
            # Layer 1: Resonant swept center frequency band
            cf = 320.0 + 2200.0 * math.sin(math.pi * progress)
            env = (math.sin(math.pi * progress)) ** 1.5
            n_val = noise.random() * 2 - 1
            sig1 = n_val * 0.65
            # Layer 2: Low-frequency air displacement
            sub_pitch = 90.0 + 120.0 * math.sin(math.pi * progress)
            sig2 = math.sin(2 * math.pi * sub_pitch * time_seconds) * 0.35
            signal = (sig1 + sig2) * env

        raw_samples.append(signal)

    # IIR Lowpass / smoothing filter to remove harsh aliasing
    filtered_samples = []
    y = 0.0
    cutoff = 4200.0 if kind == "whoosh" else (5500.0 if kind == "riser" else 3600.0)
    alpha = (2 * math.pi * cutoff / sample_rate) / (2 * math.pi * cutoff / sample_rate + 1)
    for s in raw_samples:
        y += alpha * (s - y)
        filtered_samples.append(y)

    samples = bytearray()
    for s in filtered_samples:
        amplitude = max(-1.0, min(1.0, s * 0.78))
        samples.extend(int(amplitude * 32767).to_bytes(2, "little", signed=True))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples)


def generate_procedural_bgm(output_path: Path, duration_seconds: float, seed: int = 42) -> None:
    sample_rate = 48000
    total_samples = int(sample_rate * max(5.0, duration_seconds + 3.0))
    bpm = 85.0
    beat_len = 60.0 / bpm
    chord_len = beat_len * 4.0

    # Ambient tech progression: Dm9, Bbmaj7, Fsus2, C9
    chords = [
        [146.83, 174.61, 220.00, 293.66, 329.63],
        [116.54, 146.83, 174.61, 220.00, 261.63],
        [87.31, 130.81, 174.61, 220.00, 261.63],
        [130.81, 164.81, 196.00, 261.63, 293.66],
    ]
    sub_roots = [73.42, 58.27, 43.65, 65.41]

    raw_samples = []
    rnd = random.Random(seed)

    for i in range(total_samples):
        t = i / sample_rate
        chord_idx = int(t / chord_len) % len(chords)
        t_chord = t % chord_len
        chord = chords[chord_idx]
        sub_root = sub_roots[chord_idx]

        # Layer 1: Lush detuned chord pad
        env = min(1.0, t_chord / 0.4) * math.exp(-t_chord / 4.5)
        pad_sig = 0.0
        for note in chord:
            # Dual detuned oscillators for chorus warmth
            pad_sig += math.sin(2 * math.pi * (note - 0.3) * t) * 0.08
            pad_sig += math.sin(2 * math.pi * (note + 0.3) * t) * 0.08
            pad_sig += math.sin(2 * math.pi * (note * 2.0) * t) * 0.025

        # Layer 2: Warm Sub-bass
        sub_env = min(1.0, t_chord / 0.2) * math.exp(-t_chord / 3.8)
        sub_sig = math.sin(2 * math.pi * sub_root * t) * sub_env * 0.22

        # Layer 3: Soft heartbeat / pulse
        t_beat = t % beat_len
        kick_env = math.exp(-t_beat * 14.0)
        kick = math.sin(2 * math.pi * 50.0 * t) * kick_env * 0.12

        # Layer 4: Delicate filtered high tick / marimba shimmer
        t_semi = t % (beat_len / 2.0)
        tick_env = math.exp(-t_semi * 42.0)
        tick = (rnd.random() * 2 - 1) * tick_env * 0.018

        val = pad_sig * env + sub_sig + kick + tick
        raw_samples.append(val)

    # IIR Gentle Lowpass Filter (~1600 Hz cutoff) for smooth cinematic warm texture
    cutoff = 1600.0
    alpha = (2 * math.pi * cutoff / sample_rate) / (2 * math.pi * cutoff / sample_rate + 1)
    filtered_samples = []
    y = 0.0
    for s in raw_samples:
        y += alpha * (s - y)
        filtered_samples.append(y)

    samples = bytearray()
    for s in filtered_samples:
        val = max(-1.0, min(1.0, s * 0.72))
        samples.extend(int(val * 32767).to_bytes(2, "little", signed=True))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples)


def convert_audio_to_wav(source: Path, destination: Path, project_dir: Path) -> None:
    subprocess.run(
        [
            ffmpeg_path(project_dir),
            "-y",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-codec:a",
            "pcm_s16le",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )


def ensure_scene_motion_variety(scenes: list[dict[str, Any]], seed: int = 0) -> None:
    for field, options in (("motion", sorted(SCENE_MOTIONS)), ("effect", sorted(SCENE_EFFECTS))):
        used: set[str] = set()
        for scene in scenes:
            scene_source = f"{seed}:{scene['title']}:{scene['narration']}:{scene[field]}"
            preferred_index = int.from_bytes(
                hashlib.sha256(scene_source.casefold().encode("utf-8")).digest()[:4],
                "big",
            ) % len(options)
            value = options[preferred_index]
            if value not in used:
                scene[field] = value
                used.add(value)
                continue
            replacement = next(
                (options[(preferred_index + offset) % len(options)] for offset in range(len(options))
                 if options[(preferred_index + offset) % len(options)] not in used),
                value,
            )
            scene[field] = replacement
            used.add(replacement)


def normalize_visual_style(style: Any, topic: str) -> str:
    if isinstance(style, str) and style.strip().lower() in VISUAL_STYLES:
        return style.strip().lower()

    topic_lower = topic.lower()
    topic_style_keywords = {
        "forest": ("nature", "climate", "health", "healthcare", "biology", "ocean", "animal"),
        "ember": ("history", "business", "money", "economy", "war", "culture"),
        "violet": ("art", "creativity", "music", "design", "mind", "psychology"),
        "cyber": ("technology", "software", "computer", "ai", "data", "space"),
    }
    for visual_style, keywords in topic_style_keywords.items():
        if any(re.search(rf"\b{re.escape(keyword)}\b", topic_lower) for keyword in keywords):
            return visual_style

    style_index = hashlib.sha256(topic.casefold().encode("utf-8")).digest()[0] % len(VISUAL_STYLES)
    return sorted(VISUAL_STYLES)[style_index]


def normalize_youtube_metadata(metadata: Any, topic: str) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        metadata = {}

    raw_title = metadata.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title:
        title = f"{topic.strip()} | Explained"
    title = title[:100].rstrip()

    raw_description = metadata.get("description")
    description = raw_description.strip() if isinstance(raw_description, str) else ""
    if not description:
        description = (
            f"Learn about {topic.strip()} in this concise explainer, covering the key ideas "
            "and practical takeaways."
        )

    raw_pinned = metadata.get("pinnedComment")
    pinned_comment = raw_pinned.strip() if isinstance(raw_pinned, str) else ""
    if not pinned_comment:
        pinned_comment = f"What do you think is the biggest takeaway about {topic.strip()}? Drop your thoughts below 👇"

    if pinned_comment and pinned_comment.casefold() not in description.casefold():
        description = f"{description[:4500].rstrip()}\n\n💬 Join the discussion: {pinned_comment}"

    raw_hashtags = metadata.get("hashtags", [])
    if not isinstance(raw_hashtags, list):
        raw_hashtags = []
    hashtags: list[str] = []
    for item in raw_hashtags:
        if isinstance(item, str):
            hashtag = re.sub(r"[^\w]", "", item.strip().lstrip("#"), flags=re.UNICODE)
            if hashtag and hashtag.casefold() not in {tag.casefold() for tag in hashtags}:
                hashtags.append(hashtag)
        if len(hashtags) == 3:
            break
    if not hashtags:
        hashtags = ["Shorts", "Explained"]

    hashtag_line = " ".join(f"#{hashtag}" for hashtag in hashtags)
    if not all(f"#{hashtag}".casefold() in description.casefold() for hashtag in hashtags):
        description = f"{description[:4800].rstrip()}\n\n{hashtag_line}".strip()
    description = description[:5000].rstrip()

    raw_tags = metadata.get("tags", [])
    if not isinstance(raw_tags, list):
        raw_tags = []
    tags: list[str] = []
    for item in raw_tags:
        if not isinstance(item, str):
            continue
        tag = item.strip().lstrip("#")[:100]
        if tag and tag.casefold() not in {existing.casefold() for existing in tags}:
            tags.append(tag)
        if len(tags) >= 30:
            break
    if not tags:
        tags = [topic[:100], "explained", "education"]
    while sum(len(tag) for tag in tags) > 500:
        tags.pop()

    return {
        "title": title,
        "description": description,
        "hashtags": hashtags,
        "tags": tags,
        "pinnedComment": pinned_comment,
    }


def generate_script(
    topic: str,
    api_key: str | None = None,
    video_mode: str = "short",
    api_keys: list[str] | None = None,
    hook_style: str = "curiosity",
    language: str = "english",
    voice: str | None = None,
) -> tuple[list[dict[str, Any]], str, dict[str, Any]]:
    keys = api_keys or get_gemini_api_keys(api_key)
    if not keys:
        raise ValueError("A Gemini API key is required to generate a script")
    if video_mode not in VIDEO_MODES:
        raise ValueError(f"Unsupported video mode {video_mode!r}; expected 'short' or 'long'")
    if video_mode == "long":
        scene_count = LONG_FORM_SCENE_COUNT
        narration_guidance = "about 45 to 55 words"
        opening_guidance = "a natural, curiosity-building opening of about 25 to 35 words"
        scene_structure = """
For the long-form video:
- Organize the 24 scenes into exactly 6 consecutive chapters, with 4 visual beats per chapter.
- Every scene must include "chapterNumber" (1 through 6) and "chapterTitle" (the same short title on all 4 scenes in that chapter).
- Chapter 1 should establish the hook and stakes; chapters 2–5 should build the explanation with a worked example; chapter 6 should summarize practical takeaways and close naturally.
- Aim for 1150 to 1300 spoken words total, enough for a 6–8 minute narration. Each beat should develop one useful idea without filler.
- Use one shared "imageQuery" for all 4 beats within a chapter, and a distinct relevant query for each chapter. Queries must describe concrete, photorealistic stock-photo subjects and settings, not abstract diagrams or glowing networks. This lets Remotion reuse one background image per chapter while the foreground visual changes.
- Keep claims factual; include statistics only when supported and explain technical terms in plain language. Do not claim access to hidden chain-of-thought; describe observable planning steps, tool calls, and results.
- Never display full narration as on-screen copy. Each scene's "overlayText" must be a concise 3–7 word phrase; avoid paragraphs and duplicate captions.
"""
        pacing_guidance = (
            "Target a complete 6–8 minute landscape explainer, not a short stretched to fill time."
        )
        image_query_guidance = (
            "a concrete, searchable real-world photo query shared by every beat in its chapter"
        )
        overlay_text_schema = (
            '- "overlayText": a concise 3 to 7 word on-screen phrase, not narration\n'
        )
    else:
        scene_count = SHORT_FORM_SCENE_COUNT
        narration_guidance = "strictly 8 to 14 words per scene, punchy and conversational (~160 WPM)"
        hook_styles_guidance = {
            "contrarian": (
                "a provocative, myth-busting spoken hook challenging a common belief or assumption in 6 to 10 words, "
                "such as 'Everything you were told about X is wrong' or 'Stop doing X the hard way'"
            ),
            "secret": (
                "an insider mystery hook revealing an unseen or hidden mechanism in 6 to 10 words, "
                "such as 'Here is the hidden trick inside every X' or 'What engineers never tell you about X'"
            ),
            "story": (
                "a dramatic, high-stakes narrative opening anchored to a real event or catalyst in 6 to 10 words, "
                "such as 'In 2004, a single typo destroyed...' or 'How one quiet mistake changed everything'"
            ),
            "fomo": (
                "an urgent, future-focused warning or wake-up call in 6 to 10 words, "
                "such as 'If you use X in 2026, watch this now' or 'This new change makes X obsolete'"
            ),
            "curiosity": (
                "a natural, surprising or curiosity-building spoken hook of 6 to 10 words"
            ),
        }
        opening_guidance = hook_styles_guidance.get(
            hook_style, hook_styles_guidance["curiosity"]
        )
        scene_structure = f"""
For short-form video (exactly {SHORT_FORM_SCENE_COUNT} scenes, 35 to 45 seconds total):
- Scene 1 is the high-retention HOOK: first spoken word must be spoken immediately; punchy 8-12 words.
- Scenes 2 through {SHORT_FORM_SCENE_COUNT - 1} develop core engineering concepts with clear technical visuals.
- The FINAL scene (Scene {SHORT_FORM_SCENE_COUNT}) is the closing Call-To-Action (CTA):
  - "title": "Get the Free Cheat Sheet"
  - "narration": A natural, engaging invitation asking viewers to drop any comment below to get the detailed technical cheat sheet sent directly to their DMs (8 to 14 words).
  - The final spoken sentence MUST echo the opening hook question or premise for a seamless infinite loop.
  - "labels": ["💬 Comment Below", "📄 Free Cheat Sheet", "🚀 Sent to DM"]
  - "sceneType": "visual" or "diagram"
"""
        pacing_guidance = "Target a fast-paced, high-retention short-form video of 35 to 45 seconds total."
        image_query_guidance = (
            "a concise, specific, topic-relevant search description for this scene's background image; "
            "make each scene distinct, with one clear subject and no text"
        )
        overlay_text_schema = ""

    language_guidance = ""
    tenglish_v2_script = None
    if is_pocket_tts_voice(voice) and language == "telugu":
        pocket_script_mode = "telugu_unicode"
    elif is_pocket_tts_voice(voice) and language in ("telugish", "tanglish"):
        pocket_script_mode = "tenglish_unicode"
    else:
        pocket_script_mode = "roman_tenglish"

    if language in ("telugu", "telugish", "tanglish"):
        if os.getenv("TENGLISH_SCRIPT_V2", "1") == "1" and video_mode == "short":
            try:
                from orchestrator.tenglish_script import generate_tenglish_script
                tenglish_v2_script, _ = generate_tenglish_script(
                    topic=topic,
                    hook_style=hook_style,
                    api_keys=keys,
                    script_mode=pocket_script_mode,
                )
            except Exception as exc:
                print(f"Notice: Tenglish V2 script generation failed ({exc}); falling back to V1 prompt.")
                tenglish_v2_script = None

        if tenglish_v2_script:
            language_guidance = f"""
LANGUAGE REQUIREMENT (PRE-APPROVED VOICEOVER SCRIPT):
We have already written the exact high-retention 6-beat voiceover script for this video:
\"\"\"
{tenglish_v2_script}
\"\"\"
You MUST distribute the sentences of these 6 paragraphs across the {scene_count} scenes in exact chronological order:
- Scene 1 gets Beat 1 (the hook sentences).
- Scenes 2 through {scene_count - 1} develop the explanation using Beats 2 through 5 sentences in chronological order.
- Scene {scene_count} gets Beat 6 (the closing takeaway and question).
Do not alter, replace, or re-translate these words in "narration"; use the exact sentences provided.
The "title" and "hookText" should be punchy Telugish/English (e.g. "Me Phone Lo 3nm Chip!").
The "youtubeMetadata" title, description, and hashtags should also blend Telugish and English keywords for viral search reach.
"""
            if pocket_script_mode == "tenglish_unicode":
                language_guidance += """
CAPTION DISPLAY REQUIREMENT (IMPORTANT):
For each scene, ALSO include a "captionNarration" field containing the exact same spoken sentence written in clean, easy-to-read Romanized Tenglish (English/Latin letters, e.g. "Meeru oka chinna room lo seating plan tayaru chesthunnaru.") for on-screen viewer subtitles, while keeping "narration" in the exact Telugu Unicode + English script above for TTS pronunciation.
"""
        elif pocket_script_mode == "telugu_unicode":
            language_guidance = """
LANGUAGE REQUIREMENT (CRITICAL — PURE TELUGU UNICODE FOR POCKET TTS):
- Write ALL "narration" text strictly in native Telugu Unicode script (తెలుగు లిపి).
- Express concepts cleanly in natural, conversational spoken Telugu with NO English/Roman words in "narration".
- Output ONLY spoken narration text in "narration" — no emojis, bullet points, asterisks, markdown, or timestamps.
- Write numbers and years as spoken Telugu words or clean spoken units, and use commas, full stops, and em-dashes (—) for natural pauses.
- Keep "title" and "hookText" concise and readable, and blend Telugu/English keywords in "youtubeMetadata" for search reach.
"""
        elif pocket_script_mode == "tenglish_unicode":
            language_guidance = """
LANGUAGE REQUIREMENT (CRITICAL — CODE-MIXED TELUGU UNICODE + ENGLISH FOR POCKET TTS):
- Write every Telugu word in "narration" strictly in native Telugu Unicode script (తెలుగు లిపి). NEVER transliterate Telugu into English/Roman letters (no Tinglish like "Oka chinna village lo" — write "ఒక చిన్న village లో").
- Keep natural English words, tech terms, and everyday nouns in standard English spelling (e.g., "ఒకరోజు తను create చేసిన ఒక simple tool, overnight లో viral అయిపోయింది.").
- Output ONLY spoken narration text in "narration" — no emojis, bullet points, asterisks, markdown, or timestamps.
- Write numbers and years in spoken words or clean spoken units, and use commas, full stops, and em-dashes (—) generously for natural pacing.
- For each scene, ALSO include a "captionNarration" field with the exact same spoken sentence written in clean, easy-to-read Romanized Tenglish (English/Latin letters) for on-screen viewer captions.
- Keep "title" and "hookText" punchy Telugish/English (e.g. "Me Phone Lo 3nm Chip!"), and blend Telugish/English keywords in "youtubeMetadata" for search reach.
"""
        else:
            language_guidance = """
LANGUAGE REQUIREMENT (CRITICAL):
- Write the entire narration in high-energy, conversational 'Telugish' (conversational Telugu spoken words written phonetically in English/Latin letters, also known as Tanglish / Telugu-English).
- TONE & CREATOR PERSONA: Energetic, friendly tech YouTuber vibe (like a passionate developer explaining crazy tech stories or architecture secrets to close friends).
- APPROVED ENGAGING SLANG: Use warm, punchy, conversational creator terms like:
  - "Mawa!", "Bro!" (e.g., "Mawa, okkasaari idi imagine cheskondi...", "Bro, ee code lo unna bug chusara? Mind block aipothundi!")
  - "Scene cut chesthe..." (for dramatic plot pivots or unexpected turns)
  - "Twist entante..." (for revealing shocking engineering flaws or tricks)
  - "Okkasaari idi chudandi..." / "Okkasaari alochinchandi..."
  - "Developer mind block aipoindi bro!"
  - "Direct ga production lo blast aindi!"
  - "Vammo!" / "Asalu em jarigindante..."
- STRICT PROHIBITION (VERY IMPORTANT): DO NOT use "Rey" under any circumstances! (It sounds rude, aggressive, or disrespectful to viewers/professionals). Always stick to warm, friendly terms like "Mawa", "Bro", or friendly plural "Friends".
- Keep all technical terms, tool names, acronyms, and proper nouns in clean standard English (e.g. "3-nanometer silicon chip", "EUV lithography", "BGP routing table", "PostgreSQL", "Kafka cluster", "memory registers", "GPU", "microservices").
- SPOKEN NUMBERS RULE (VERY IMPORTANT): NEVER write bare multi-digit numbers, years, or percentages as digits inside "narration" (like "2023", "100", "500", "99%"). Always write them out naturally as spoken words (e.g. "rendu vela iravai moodu" or "two thousand twenty-three", "vandha" or "one hundred"), so the voiceover never reads digits one-by-one like "rendu sunna rendu moodu". Keep digits only in visualData/labels.
- Example: "Mawa! Me smart phone lo unde three-nanometer silicon chip ni laser tho ela print chestharo thelusa? Scene cut chesthe, ASML world-class machine mind-blowing tech use chesthondi bro! Ee video lo chuddam."
- The "title" and "hookText" should be punchy Telugish/English (e.g. "Me Phone Lo 3nm Chip!").
- The "youtubeMetadata" title, description, and hashtags should also blend Telugish and English keywords for viral search reach.
"""

    prompt = f"""
Create a narrated explainer about: {topic}

Return only valid JSON as an object with:
- "visualStyle": one art direction chosen to fit the topic: "cyber", "ember", "forest", or "violet"
- "scenes": an array of exactly {scene_count} scenes, in story order
- "youtubeMetadata": an object with:
  - "title": compelling, accurate, searchable YouTube title under 100 characters
  - "description": informative, natural YouTube description under 4500 characters
  - "hashtags": an array of 3 relevant hashtags, without the # character
  - "tags": an array of 8 to 15 relevant search tags/keyword phrases
  - "pinnedComment": a high-engagement question or debate prompt to pin in the comments to boost audience comments
Use the topic and actual script to choose SEO keywords. Avoid keyword stuffing,
unverified claims, misleading clickbait, and duplicate tags. Keep the title
readable and specific to the topic. The description should summarize the video,
include relevant search phrases naturally, and end with the hashtags.
Style guidance: cyber is electric and technical; ember is warm and cinematic;
forest is organic and natural; violet is imaginative and artistic. Choose the
style that best fits this specific topic, not a random style.
Every scene must contain:
- "title": short heading (maximum 7 words)
- "narration": natural spoken sentence(s), {narration_guidance}. Spell out multi-digit numbers, years, and percentages as natural spoken words in "narration" (e.g. "two thousand twenty-three", "one hundred", "ninety-nine point nine percent") so TTS never reads digits individually; keep digits only in "visualData" and "labels".
- "keywords": an array of 1 to 3 punchy spoken emphasis words or short phrases that occur in that scene's narration
- "sceneType": one of "hook", "3d-hologram", "isometric-circuit", "neural-synapse", "code-terminal", "comparison", "code", "stat", "diagram", "visual"
- "imageQuery": {image_query_guidance}
{overlay_text_schema}- "visualData": a type-specific object:
  - 3d-hologram: {{"modelType": "microchip" | "globe" | "cube", "badge": string, "specs": [{{"label": string, "value": string}}]}} (Physical 3D tech: microchips, satellites, orbital optics, hardware dies)
  - isometric-circuit: {{"coreLabel": string, "components": [{{"name": string, "status": string}}], "dataFlowText": string}} (Kurzgesagt/ByteByteGo 2.5D: data buses, electricity, signal propagation)
  - neural-synapse: {{"architecture": string, "activeEquation": string, "metrics": [{{"label": string, "value": string}}]}} (3Blue1Brown: AI neural weights, mathematical transforms, machine learning)
  - code-terminal: {{"filename": string, "language": string, "code": string, "command": string, "output": string, "memoryDump": [{{"address": string, "hex": string, "desc": string}}]}} (Fireship: live code execution, kernel panics, exploits, memory addresses)
  - comparison: {{"leftTitle": string, "leftPoints": string[], "rightTitle": string, "rightPoints": string[]}}
  - code: {{"language": string, "code": string, "highlightLines": number[], "fatalLine"?: number, "errorBadge"?: string}} (Fireship/Veritasium style: highlight critical bug lines, or fatalLine with errorBadge like '⚠️ LINE OF DEATH' or '💥 CRASH TRIGGER' to trigger a 1.4x punch-zoom and pulsing red alert)
  - stat: {{"value": string, "label": string, "subtext": string}} (High-impact metric like '$370,000,000', '99.99%', '8.5ms' to trigger an animated rolling metric ticker)
  - diagram: {{"nodes": [{{"id": string, "label": string}}], "edges": [{{"from": string, "to": string, "label": string}}]}}
  - hook or visual: {{"imageQuery": concise, specific image-search description}}
- "motion": one of "rise", "slide-left", "slide-right", "zoom", "float", "3d-swoop", or "tilt-down"
- "effect": one of "glow", "orbit", "ripple", "particles", or "bokeh"
- "labels": 2 to 4 short visual labels, not sentences
- "values": optional array of numbers from 1 to 100, used only for a stat
Choose a different motion and effect for each scene. Match them to the scene's
meaning and visual type, while keeping all scenes within the single video-wide
visualStyle and palette.

The FIRST scene is a special opening hook and must contain:
- "sceneType": "hook"
- "narration": {opening_guidance}
- "hookText": a concise on-screen phrase of 2 to 5 words (not a caption)
- "visualCue": one concrete visual metaphor, maximum 15 words, suitable for animated vector graphics
- "visualData": {{"imageQuery": a concise real-world image that complements the hook}}
- "imageQuery": a concrete, searchable real-world photo that complements the hook
- "labels": 2 to 4 short visual elements that support the metaphor

Choose scene types that best explain each narration. Use concise, factual code examples,
meaningful statistics only when supported by the topic, and diagrams with valid node IDs.
Make visuals explain the narration; do not make a text-card storyboard.
{scene_structure}
{pacing_guidance}
{language_guidance}
Do not use markdown or code fences.
"""
    from .gemini_client import (
        get_gemini_text_models,
        parse_json_lenient,
        post_gemini_generate_content,
    )

    request_payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
        },
    }
    response, used_model = post_gemini_generate_content(
        request_payload,
        keys,
        timeout=GEMINI_SCRIPT_TIMEOUT,
        max_attempts_per_key=GEMINI_SCRIPT_MAX_ATTEMPTS,
        label="Gemini script",
        post_fn=requests.post,
    )
    print(f"Script generated using model: {used_model}")
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise ValueError("Gemini returned no script candidates")
    text = candidates[0]["content"]["parts"][0]["text"].strip()
    def _extract_script_parts(
        payload_obj: Any,
    ) -> tuple[Any, Any, Any]:
        if isinstance(payload_obj, list):
            return payload_obj, None, None
        if isinstance(payload_obj, dict):
            return (
                payload_obj.get("scenes"),
                payload_obj.get("visualStyle"),
                payload_obj.get("youtubeMetadata"),
            )
        return None, None, None

    retry_reason: str | None = None
    raw_scenes: Any = None
    requested_style: Any = None
    raw_youtube_metadata: Any = None
    try:
        generated = parse_json_lenient(text)
        raw_scenes, requested_style, raw_youtube_metadata = _extract_script_parts(generated)
        if not isinstance(raw_scenes, list) or len(raw_scenes) != scene_count:
            got = len(raw_scenes) if isinstance(raw_scenes, list) else type(raw_scenes).__name__
            retry_reason = f"expected {scene_count} scenes, got {got}"
    except json.JSONDecodeError as parse_err:
        retry_reason = f"invalid JSON ({parse_err})"

    if retry_reason is not None:
        all_models = get_gemini_text_models()
        remaining = tuple(m for m in all_models if m != used_model)
        if not remaining:
            raise ValueError(f"Gemini must return exactly {scene_count} scenes ({retry_reason})")
        print(
            f"Notice: {used_model} returned {retry_reason}; "
            f"retrying with fallback model {remaining[0]}..."
        )
        retry_resp, retry_model = post_gemini_generate_content(
            request_payload,
            keys,
            models=remaining,
            timeout=GEMINI_SCRIPT_TIMEOUT,
            max_attempts_per_key=2,
            label="Gemini script",
            post_fn=requests.post,
        )
        print(f"Script generated using fallback model: {retry_model}")
        retry_candidates = retry_resp.json().get("candidates", [])
        if not retry_candidates:
            raise ValueError("Gemini returned no script candidates")
        generated = parse_json_lenient(retry_candidates[0]["content"]["parts"][0]["text"])
        raw_scenes, requested_style, raw_youtube_metadata = _extract_script_parts(generated)

    if not isinstance(raw_scenes, list) or len(raw_scenes) != scene_count:
        raise ValueError(f"Gemini must return exactly {scene_count} scenes")
    normalized = [normalize_scene(scene, index) for index, scene in enumerate(raw_scenes)]
    if video_mode == "long":
        normalize_long_form_overlay_text(normalized)
        validate_long_form_scenes(normalized)
    ensure_scene_motion_variety(normalized, create_visual_seed(topic, normalized))
    if not normalized[0]["hookText"]:
        raise ValueError("Gemini's opening scene must include a short hookText")
    if not normalized[0]["visualCue"]:
        raise ValueError("Gemini's opening scene must include a visualCue")
    return (
        normalized,
        normalize_visual_style(requested_style, topic),
        normalize_youtube_metadata(raw_youtube_metadata, topic),
    )


def _synthesize_windows_sapi(
    text: str,
    output_path: Path,
    project_dir: Path,
    rate: str,
    volume: str,
) -> None:
    wav_path = output_path.with_suffix(".wav")
    escaped_text = text.replace("'", "''")
    escaped_path = str(wav_path).replace("'", "''")
    rate_percent = float(re.search(r"[+-]?\d+(?:\.\d+)?", rate).group())
    volume_percent = float(re.search(r"[+-]?\d+(?:\.\d+)?", volume).group())
    sapi_rate = max(-10, min(10, round(rate_percent / 6)))
    sapi_volume = max(0, min(100, round(100 * (1 + volume_percent / 100))))
    powershell_script = (
        "Add-Type -AssemblyName System.Speech;"
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$synth.SetOutputToWaveFile('{escaped_path}');"
        f"$synth.Rate = {sapi_rate};"
        f"$synth.Volume = {sapi_volume};"
        f"$synth.Speak('{escaped_text}');"
        "$synth.Dispose();"
    )
    subprocess.run(
        [
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
            "-NoProfile",
            "-Command",
            powershell_script,
        ],
        check=True,
    )
    convert_audio(wav_path, output_path, project_dir)
    wav_path.unlink(missing_ok=True)


async def _synthesize_edge_tts(
    text: str,
    output_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    volume: str,
    project_dir: Path,
) -> str:
    communicate = edge_tts.Communicate(
        text,
        voice,
        rate=rate,
        pitch=pitch,
        volume=volume,
    )
    await communicate.save(str(output_path))
    return f"Edge TTS ({voice})"


async def create_voiceover(
    text: str,
    output_path: Path,
    voice: str,
    project_dir: Path,
    rate: str,
    pitch: str,
    volume: str,
    api_key: str | None,
    gemini_tts_models: tuple[str, ...],
    gemini_tts_voice: str,
    api_keys: list[str] | None = None,
    elevenlabs_api_keys: list[str] | None = None,
    elevenlabs_voice: str = ELEVENLABS_DEFAULT_VOICE,
    elevenlabs_model: str = ELEVENLABS_DEFAULT_MODEL,
    language: str = "english",
) -> str:
    eleven_keys = elevenlabs_api_keys or get_elevenlabs_api_keys()
    if is_pocket_tts_voice(voice):
        pocket_voice_id = parse_pocket_tts_voice_id(voice)
        pocket_wav_path = output_path.with_suffix(".pocket.wav")
        try:
            generate_pocket_tts_speech(
                text=text,
                output_path=pocket_wav_path,
                voice_id=pocket_voice_id,
            )
            convert_audio(pocket_wav_path, output_path, project_dir)
            pocket_wav_path.unlink(missing_ok=True)
            return f"Pocket TTS ({pocket_voice_id})"
        except Exception as pocket_err:
            pocket_wav_path.unlink(missing_ok=True)
            print(f"Pocket TTS failed ({pocket_err}); falling back to configured TTS chain.")

    omnivoice_url = os.getenv("OMNIVOICE_API_URL", "").strip()
    is_omnivoice = is_omnivoice_voice(voice) or (
        language in ("telugu", "telugish", "tanglish")
        and bool(omnivoice_url)
        and not is_elevenlabs_voice(voice)
        and not is_gemini_voice(voice)
        and not is_pocket_tts_voice(voice)
    )

    if is_omnivoice:
        voice_id, instruct = parse_omnivoice_spec(voice)
        if not voice_id and not instruct:
            voice_id = os.getenv("OMNIVOICE_VOICE_ID", "").strip() or None
        omni_lang = "Telugu" if language in ("telugu", "telugish", "tanglish") else None
        omni_wav_path = output_path.with_suffix(".omnivoice.wav")
        try:
            audio_data = generate_omnivoice_speech(
                text=text,
                api_url=omnivoice_url or None,
                voice_id=voice_id,
                instruct=instruct,
                language=omni_lang,
            )
            omni_wav_path.write_bytes(audio_data)
            convert_audio(omni_wav_path, output_path, project_dir)
            omni_wav_path.unlink(missing_ok=True)
            label = f"instruct:{instruct}" if instruct else (voice_id or "default")
            return f"OmniVoice TTS ({label})"
        except Exception as omni_err:
            omni_wav_path.unlink(missing_ok=True)
            print(f"OmniVoice TTS failed ({omni_err}); falling back to configured TTS chain.")

    is_eleven = (
        is_elevenlabs_voice(voice)
        or voice.lower() in ("elevenlabs", "eleven")
        or (language in ("telugu", "telugish", "tanglish") and bool(eleven_keys))
    )

    if is_eleven:
        target_eleven_voice = (
            voice
            if is_elevenlabs_voice(voice) and voice not in {"elevenlabs", "eleven"}
            else elevenlabs_voice
        )
        if eleven_keys:
            eleven_errors: list[str] = []
            for key_idx, current_key in enumerate(eleven_keys):
                key_tag = mask_key(current_key)
                try:
                    audio_data = generate_elevenlabs_speech(
                        text=text,
                        api_key=current_key,
                        voice_id=target_eleven_voice,
                        model_id=elevenlabs_model,
                    )
                    output_path.write_bytes(audio_data)
                    return f"ElevenLabs TTS ({elevenlabs_model}/{target_eleven_voice} via account {key_tag})"
                except Exception as eleven_err:
                    err_str = str(eleven_err)
                    eleven_errors.append(f"{target_eleven_voice} on {key_tag}: {err_str}")
                    print(f"ElevenLabs TTS failed on account {key_tag}: {err_str}")
                    if "quota" in err_str.lower() or "429" in err_str:
                        if key_idx + 1 < len(eleven_keys):
                            print(
                                f"Rolling over to next ElevenLabs account in pool ({key_idx + 2}/{len(eleven_keys)})..."
                            )
                            continue
            fallback_voice = (
                EDGE_TELUGU_VOICE
                if language in ("telugu", "telugish", "tanglish")
                else FALLBACK_EDGE_VOICE
            )
            print(
                f"All configured ElevenLabs accounts exhausted ({'; '.join(eleven_errors)}). "
                f"Falling back to Edge TTS ({fallback_voice})."
            )
            return await _synthesize_edge_tts(
                text, output_path, fallback_voice, rate, pitch, volume, project_dir
            )

    keys = api_keys or get_gemini_api_keys(api_key)
    gemini_selected = is_gemini_voice(voice)
    target_gemini_voice = voice if gemini_selected else gemini_tts_voice

    if gemini_selected:
        if keys:
            gemini_wav_path = output_path.with_suffix(".gemini.wav")
            model_errors: list[str] = []
            for key_idx, current_key in enumerate(keys):
                key_tag = mask_key(current_key)
                account_had_quota_error = False
                for model in gemini_tts_models:
                    try:
                        audio_data = generate_gemini_speech(
                            text=text,
                            api_key=current_key,
                            model=model,
                            voice=target_gemini_voice,
                        )
                        gemini_wav_path.write_bytes(audio_data)
                        convert_audio(gemini_wav_path, output_path, project_dir)
                        gemini_wav_path.unlink(missing_ok=True)
                        return f"Gemini TTS ({model}/{target_gemini_voice} via account {key_tag})"
                    except Exception as gemini_error:
                        err_str = str(gemini_error)
                        model_errors.append(f"{model} on {key_tag}: {err_str}")
                        print(f"Gemini TTS {model} failed on account {key_tag}: {err_str}")
                        if "429" in err_str or "ResourceExhausted" in err_str:
                            print(f"Account {key_tag} quota limit hit (HTTP 429). Attempting next option in pool...")
                            account_had_quota_error = True
                            break
                if account_had_quota_error and key_idx + 1 < len(keys):
                    print(f"Rolling over to next Gemini account in pool ({key_idx + 2}/{len(keys)})...")

            print(
                f"All configured Gemini accounts exhausted or failed ({'; '.join(model_errors)}). "
                f"Falling back to Edge TTS ({FALLBACK_EDGE_VOICE})."
            )

        try:
            return await _synthesize_edge_tts(
                text, output_path, FALLBACK_EDGE_VOICE, rate, pitch, volume, project_dir
            )
        except Exception as edge_err:
            if os.name == "nt":
                print(f"Edge TTS fallback unavailable ({edge_err}); using Windows SAPI voice.")
                _synthesize_windows_sapi(text, output_path, project_dir, rate, volume)
                return "Windows SAPI"
            raise RuntimeError(f"Gemini TTS and Edge TTS fallback failed: {edge_err}") from edge_err

    # Explicit Edge TTS voice requested (e.g. en-IN-PrabhatNeural)
    try:
        return await _synthesize_edge_tts(text, output_path, voice, rate, pitch, volume, project_dir)
    except Exception as edge_error:
        print(f"Edge TTS voice {voice} failed: {edge_error}")
        if keys:
            gemini_wav_path = output_path.with_suffix(".gemini.wav")
            for key_idx, current_key in enumerate(keys):
                key_tag = mask_key(current_key)
                for model in gemini_tts_models:
                    try:
                        audio_data = generate_gemini_speech(
                            text=text,
                            api_key=current_key,
                            model=model,
                            voice=gemini_tts_voice,
                        )
                        gemini_wav_path.write_bytes(audio_data)
                        convert_audio(gemini_wav_path, output_path, project_dir)
                        gemini_wav_path.unlink(missing_ok=True)
                        return f"Gemini TTS ({model}/{gemini_tts_voice} via account {key_tag})"
                    except Exception as gemini_err:
                        print(f"Gemini fallback model {model} failed on {key_tag}: {gemini_err}")
                        if "429" in str(gemini_err) or "ResourceExhausted" in str(gemini_err):
                            break
        if os.name == "nt":
            print("Edge TTS and Gemini fallback unavailable; using Windows SAPI voice.")
            _synthesize_windows_sapi(text, output_path, project_dir, rate, volume)
            return "Windows SAPI"
        raise RuntimeError(f"Edge TTS and Gemini TTS fallback failed: {edge_error}") from edge_error


def generate_gemini_speech(text: str, api_key: str, model: str, voice: str) -> bytes:
    if model not in GEMINI_CONTENT_TTS_MODELS | GEMINI_INTERACTIONS_TTS_MODELS:
        raise ValueError(f"Unsupported Gemini TTS model: {model}")

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    if model in GEMINI_CONTENT_TTS_MODELS:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers=headers,
            json={
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "Speak energetically and confidently, with a brisk "
                                    "conversational pace and warm, clear delivery:\n\n"
                                    f"{text}"
                                )
                            }
                        ]
                    }
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {
                            "prebuiltVoiceConfig": {"voiceName": voice}
                        }
                    },
                },
            },
            timeout=90,
        )
    else:
        response = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers=headers,
            json={
                "model": model,
                "input": [
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": (
                                            "Energetic, confident short-form video narration; "
                                            "brisk conversational pace, warm and clear."
                                        ),
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "response_format": {"type": "audio"},
                "generation_config": {"speech_config": [{"voice": voice}]},
            },
            timeout=90,
        )
    if not response.ok:
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}
        error_message = error.get("message") if isinstance(error, dict) else None
        detail = f": {error_message[:500]}" if isinstance(error_message, str) else ""
        raise RuntimeError(
            f"Gemini TTS request failed with HTTP {response.status_code}{detail}"
        )

    response_data = response.json()
    if model in GEMINI_CONTENT_TTS_MODELS:
        try:
            audio_part = next(
                part
                for part in response_data["candidates"][0]["content"]["parts"]
                if "inlineData" in part
            )
            audio_data = base64.b64decode(audio_part["inlineData"]["data"], validate=True)
            mime_type = audio_part["inlineData"].get("mimeType", "").lower()
        except (KeyError, IndexError, StopIteration, TypeError) as error:
            raise ValueError("Gemini 3.1 TTS response did not contain audio data") from error
        if mime_type in {"audio/wav", "audio/x-wav"} or audio_data.startswith(b"RIFF"):
            return audio_data
        audio_format, *mime_parameters = mime_type.split(";")
        if audio_format.strip() not in {"audio/l16", "audio/pcm"}:
            raise ValueError(f"Unsupported Gemini 3.1 TTS audio format: {mime_type or 'unknown'}")
        sample_rate = next(
            (
                int(match.group(1))
                for parameter in mime_parameters
                if (match := re.fullmatch(r"\s*rate=(\d+)\s*", parameter))
            ),
            24000,
        )
        wav_buffer = BytesIO()
        with wave.open(wav_buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(audio_data)
        return wav_buffer.getvalue()

    for step in response_data.get("steps", []):
        if step.get("type") != "model_output":
            continue
        for content in step.get("content", []):
            if content.get("type") == "audio" and isinstance(content.get("data"), str):
                audio_data = base64.b64decode(content["data"], validate=True)
                if audio_data.startswith(b"RIFF"):
                    return audio_data
                raise ValueError("Gemini TTS returned audio without a WAV header")
    raise ValueError("Gemini TTS response did not contain audio data")


def generate_elevenlabs_speech(
    text: str,
    api_key: str | None = None,
    voice_id: str | None = None,
    model_id: str | None = None,
    voice_settings: dict[str, Any] | None = None,
) -> bytes:
    effective_api_key = (api_key or os.getenv("ELEVENLABS_API_KEY", "")).strip()
    if not effective_api_key:
        raise ValueError("ELEVENLABS_API_KEY is required for ElevenLabs TTS")

    chosen_voice = (voice_id or os.getenv("ELEVENLABS_VOICE_ID", ELEVENLABS_DEFAULT_VOICE)).strip()
    clean_voice = chosen_voice.split(":")[-1].strip() if ":" in chosen_voice else chosen_voice
    if clean_voice in {"elevenlabs", "eleven", ""}:
        clean_voice = ELEVENLABS_DEFAULT_VOICE

    chosen_model = (model_id or os.getenv("ELEVENLABS_MODEL", ELEVENLABS_DEFAULT_MODEL)).strip()
    if chosen_model not in ELEVENLABS_TELUGU_MODELS:
        raise ValueError(
            f"Unsupported or non-Telugu ElevenLabs model: '{chosen_model}'. "
            f"Strictly allowed Telugu models are: {sorted(ELEVENLABS_TELUGU_MODELS)}"
        )

    def _format_error(resp: requests.Response) -> str:
        try:
            data = resp.json()
            if isinstance(data, dict):
                detail = data.get("detail")
                if isinstance(detail, dict):
                    status = detail.get("status") or detail.get("code") or ""
                    msg = detail.get("message") or ""
                    if status and msg:
                        return f"[{status}] {msg}"
                    if msg:
                        return msg
                elif isinstance(detail, str):
                    return detail
                return json.dumps(data)
        except Exception:
            pass
        return resp.text.strip() or f"HTTP {resp.status_code}"

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{clean_voice}?output_format=mp3_44100_128"
    headers = {
        "xi-api-key": effective_api_key,
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "audio/mpeg",
    }
    payload: dict[str, Any] = {
        "text": text,
        "model_id": chosen_model,
    }
    if voice_settings:
        payload["voice_settings"] = voice_settings

    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    response = requests.post(url, headers=headers, data=payload_bytes, timeout=60)

    # Handle Free tier library voice restriction (HTTP 402 payment_required)
    if response.status_code == 402:
        err_detail = _format_error(response)
        fallback_voice = (
            ELEVENLABS_FALLBACK_FREE_VOICE
            if clean_voice == ELEVENLABS_DEFAULT_VOICE
            else ELEVENLABS_DEFAULT_VOICE
        )
        print(
            f"ElevenLabs voice '{clean_voice}' returned payment required ({err_detail}). "
            f"Auto-falling back to free-tier premade voice '{fallback_voice}'..."
        )
        fallback_url = f"https://api.elevenlabs.io/v1/text-to-speech/{fallback_voice}?output_format=mp3_44100_128"
        fallback_resp = requests.post(fallback_url, headers=headers, data=payload_bytes, timeout=60)
        if fallback_resp.status_code == 200:
            return fallback_resp.content
        response = fallback_resp

    if response.status_code == 429 or "quota_exceeded" in response.text.lower():
        err_detail = _format_error(response)
        raise QuotaExceededError(
            f"ElevenLabs account quota exceeded (HTTP {response.status_code}): {err_detail}"
        )

    if response.status_code != 200:
        err_detail = _format_error(response)
        raise RuntimeError(
            f"ElevenLabs TTS failed with HTTP {response.status_code}: {err_detail}"
        )

    return response.content


def generate_omnivoice_speech(
    text: str,
    api_url: str | None = None,
    api_token: str | None = None,
    voice_id: str | None = None,
    instruct: str | None = None,
    language: str | None = None,
    num_step: int = 24,
    speed: float = 1.0,
) -> bytes:
    """Synthesize speech using a remote/local OmniVoice FastAPI server."""
    base_url = (api_url or os.getenv("OMNIVOICE_API_URL", "")).strip().rstrip("/")
    if not base_url:
        raise ValueError("OMNIVOICE_API_URL is required for OmniVoice TTS")

    token = (api_token or os.getenv("OMNIVOICE_API_TOKEN", "")).strip()
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload: dict[str, Any] = {
        "text": text,
        "num_step": num_step,
        "speed": speed,
    }
    if voice_id:
        payload["voice_id"] = voice_id
    if instruct:
        payload["instruct"] = instruct
    if language:
        payload["language"] = language

    response = requests.post(
        f"{base_url}/synthesize",
        headers=headers,
        json=payload,
        timeout=120,
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"OmniVoice TTS failed with HTTP {response.status_code}: {response.text[:300]}"
        )
    return response.content


def convert_audio(source: Path, destination: Path, project_dir: Path) -> None:
    subprocess.run(
        [
            ffmpeg_path(project_dir),
            "-y",
            "-i",
            str(source),
            "-vn",
            "-codec:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(destination),
        ],
        check=True,
        capture_output=True,
    )


async def main_async(
    topic: str,
    api_key: str | None,
    project_dir: Path,
    voiceover: Path | None,
    bgm: Path | None,
    sfx: Path | None,
    voice: str,
    speech_rate: str,
    speech_pitch: str,
    speech_volume: str,
    gemini_tts_models: tuple[str, ...],
    gemini_tts_voice: str,
    aspect_ratio: str,
    video_mode: str,
    bgm_volume: float,
    sfx_volume: float,
    sfx_whoosh: Path | None,
    sfx_pop: Path | None,
    sfx_riser: Path | None,
    api_keys: list[str] | None = None,
    hook_style: str = "curiosity",
    language: str = "english",
    elevenlabs_voice: str = ELEVENLABS_DEFAULT_VOICE,
    elevenlabs_model: str = ELEVENLABS_DEFAULT_MODEL,
    elevenlabs_api_keys: list[str] | None = None,
    b_roll: str = "all",
    prefer_video: bool = True,
) -> None:
    keys = api_keys or get_gemini_api_keys(api_key)
    effective_api_key = keys[0] if keys else None
    validate_video_mode(video_mode, aspect_ratio)
    if video_mode == "long" and not effective_api_key:
        raise ValueError("GEMINI_API_KEY is required to generate a long-form script")
    if effective_api_key:
        scenes, visual_style, youtube_metadata = generate_script(
            topic,
            effective_api_key,
            video_mode,
            api_keys=keys,
            hook_style=hook_style,
            language=language,
            voice=voice,
        )
    elif voiceover:
        raise ValueError("GEMINI_API_KEY is required to align a supplied voiceover with generated scenes")
    else:
        print("GEMINI_API_KEY is not set; using the built-in example script.")
        scenes = [normalize_scene(scene, index) for index, scene in enumerate(FALLBACK_SCRIPT)]
        visual_style = normalize_visual_style(None, topic)
        youtube_metadata = normalize_youtube_metadata(None, topic)

    try:
        from orchestrator.dynamic_scenes import (
            apply_dynamic_scenes,
            is_dynamic_scenes_enabled,
            reset_generated_scenes,
        )
        reset_generated_scenes(project_dir)
        if effective_api_key and is_dynamic_scenes_enabled():
            apply_dynamic_scenes(
                scenes,
                topic=topic,
                visual_style=visual_style,
                project_dir=project_dir,
                api_keys=keys,
            )
    except Exception as dyn_exc:
        warnings.warn(f"Dynamic Remotion scene generation skipped ({dyn_exc}); using standard scenes.")

    public_dir = project_dir / "public" / "audio"
    public_dir.mkdir(parents=True, exist_ok=True)
    for existing in public_dir.glob("scene-*.mp3"):
        existing.unlink()

    props_scenes: list[dict[str, Any]] = []
    audio_props: dict[str, Any] = {
        "bgmVolume": bgm_volume,
        "sfxVolume": sfx_volume,
    }
    generated_voice = "provided voiceover"
    if voiceover:
        if not voiceover.is_file():
            raise FileNotFoundError(f"Voiceover file not found: {voiceover}")
        voiceover_target = public_dir / "voiceover.mp3"
        convert_audio(voiceover, voiceover_target, project_dir)
        total_duration = get_audio_duration_seconds(voiceover_target, project_dir)
        audio_props["voiceoverFile"] = "audio/voiceover.mp3"
        word_counts = [max(1, len(scene["narration"].split())) for scene in scenes]
        total_words = sum(word_counts)
        durations = [total_duration * count / total_words for count in word_counts]
    else:
        voiceover_target = public_dir / "voiceover.mp3"
        combined_narration = "\n\n".join(scene["narration"] for scene in scenes)
        generated_voice = await create_voiceover(
            combined_narration,
            voiceover_target,
            voice,
            project_dir,
            speech_rate,
            speech_pitch,
            speech_volume,
            effective_api_key,
            gemini_tts_models,
            gemini_tts_voice,
            api_keys=keys,
            elevenlabs_api_keys=elevenlabs_api_keys,
            elevenlabs_voice=elevenlabs_voice,
            elevenlabs_model=elevenlabs_model,
            language=language,
        )
        total_duration = get_audio_duration_seconds(voiceover_target, project_dir)
        audio_props["voiceoverFile"] = "audio/voiceover.mp3"
        word_counts = [max(1, len(scene["narration"].split())) for scene in scenes]
        total_words = sum(word_counts)

    # Trim leading/trailing silence from voiceover
    try:
        from orchestrator.align import trim_silence
        trimmed_temp = voiceover_target.with_name("voiceover_trimmed.mp3")
        actual_voiceover = trim_silence(voiceover_target, trimmed_temp, project_dir)
        if actual_voiceover != voiceover_target and actual_voiceover.is_file() and actual_voiceover.stat().st_size > 0:
            actual_voiceover.replace(voiceover_target)
        total_duration = get_audio_duration_seconds(voiceover_target, project_dir)
    except Exception as exc:
        warnings.warn(f"Silence trimming failed ({exc}); using original voiceover.")

    # Fit Shorts audio within 57.5s so Instagram Reels (60s limit) never chops off the closing QuizScene
    if video_mode == "short" and total_duration > 58.0:
        target_dur = 57.0
        tempo = min(1.5, total_duration / target_dur)
        if tempo > 1.01:
            try:
                sped_path = voiceover_target.with_name("voiceover_fit.mp3")
                ffmpeg = ffmpeg_path(project_dir)
                fit_res = subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v", "error",
                        "-i", str(voiceover_target),
                        "-af", f"atempo={tempo:.4f}",
                        "-c:a", "libmp3lame",
                        "-q:a", "2",
                        str(sped_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if fit_res.returncode == 0 and sped_path.is_file() and sped_path.stat().st_size > 0:
                    sped_path.replace(voiceover_target)
                    total_duration = get_audio_duration_seconds(voiceover_target, project_dir)
                    print(f"Short audio fitted to {total_duration:.2f}s (atempo={tempo:.2f}x) to preserve closing QuizScene.")
            except Exception as exc:
                warnings.warn(f"Short audio tempo fit failed ({exc}); keeping original duration.")

    validate_video_duration(total_duration, video_mode, total_words)

    # Audio-driven timing alignment with fallback
    captions = []
    audio_duration_in_frames = round(total_duration * 30)
    try:
        from orchestrator.align import align_script_to_audio
        captions, aligned_scenes, audio_duration_in_frames = align_script_to_audio(
            voiceover_target,
            scenes,
            language=language,
            project_dir=project_dir,
            fps=30,
        )
        durations = [s["durationInFrames"] / 30.0 for s in aligned_scenes]
    except Exception as exc:
        warnings.warn(f"Audio-driven alignment failed ({exc}); falling back to proportional timing.")
        from orchestrator.align import compute_fallback_timings
        captions, aligned_scenes, audio_duration_in_frames = compute_fallback_timings(
            scenes,
            total_duration,
            fps=30,
        )
        durations = [s["durationInFrames"] / 30.0 for s in aligned_scenes]

    cursor_frames = 0
    for index, (scene, duration) in enumerate(zip(aligned_scenes, durations)):
        duration_frames = scene.get("durationInFrames", max(1, round(duration * 30)))
        sfx_intent = scene_sfx_intent(scenes, index, video_mode)
        props_scenes.append(
            {
                "title": scene["title"],
                "narration": scene["narration"],
                "visualType": scene["visualType"],
                "sceneType": scene["sceneType"],
                "visualData": scene["visualData"],
                "imageQuery": scene["imageQuery"],
                "labels": scene["labels"],
                "values": scene["values"],
                "hookText": scene["hookText"],
                "visualCue": scene["visualCue"],
                "motion": scene["motion"],
                "effect": scene["effect"],
                "sfxIntent": sfx_intent,
                "audioFile": scene.get("audioFile"),
                "fromFrame": cursor_frames,
                "durationInFrames": duration_frames,
                "captions": scene.get("captions", []),
                "keywords": scene.get("keywords", []),
            }
        )
        if "overlayText" in scene:
            props_scenes[-1]["overlayText"] = scene["overlayText"]
        if "captionNarration" in scene:
            props_scenes[-1]["captionNarration"] = scene["captionNarration"]
        if "chapterNumber" in scene and "chapterTitle" in scene:
            props_scenes[-1]["chapterNumber"] = scene["chapterNumber"]
            props_scenes[-1]["chapterTitle"] = scene["chapterTitle"]
        cursor_frames += duration_frames


    visual_seed = create_visual_seed(topic, scenes)
    seed = create_visual_seed(topic)

    has_bgm = False
    for flag, source, name in (("bgm", bgm, "bgm.mp3"), ("sfx", sfx, "sfx.mp3")):
        if source:
            if not source.is_file():
                raise FileNotFoundError(f"{flag.upper()} file not found: {source}")
            convert_audio(source, public_dir / name, project_dir)
            audio_props[f"{flag}File"] = f"audio/{name}"
            if flag == "bgm":
                has_bgm = True

    if not has_bgm:
        bgm_dir = project_dir / "public" / "audio" / "bgm"
        real_bgm_files = []
        if bgm_dir.is_dir():
            real_bgm_files = sorted([
                f for f in bgm_dir.iterdir()
                if f.is_file() and f.suffix.lower() in {".mp3", ".wav", ".aac", ".m4a"}
            ])
        if real_bgm_files:
            selected_bgm = real_bgm_files[visual_seed % len(real_bgm_files)]
            audio_props["bgmFile"] = f"audio/bgm/{selected_bgm.name}"
            has_bgm = True
        else:
            bgm_target = public_dir / "ambient_bgm.wav"
            generate_procedural_bgm(bgm_target, total_duration, visual_seed)
            audio_props["bgmFile"] = "audio/ambient_bgm.wav"
    contextual_image_count = add_scene_images(
        topic,
        props_scenes,
        project_dir,
        aspect_ratio,
        video_mode,
        b_roll=b_roll,
        prefer_video=prefer_video,
    )

    sfx_sources = {"whoosh": sfx_whoosh, "pop": sfx_pop, "riser": sfx_riser}
    sfx_files: dict[str, str] = {}
    sfx_dir = project_dir / "public" / "sfx"
    for kind, source in sfx_sources.items():
        if source:
            if not source.is_file():
                raise FileNotFoundError(f"{kind.upper()} SFX file not found: {source}")
            destination = project_dir / "public" / "sfx" / f"{kind}.wav"
            convert_audio_to_wav(source, destination, project_dir)
            sfx_files[kind] = f"sfx/{kind}.wav"
        elif sfx:
            sfx_files[kind] = "audio/sfx.mp3"
        else:
            licensed_candidates = [
                sfx_dir / "licensed" / f"{kind}.wav",
                sfx_dir / "licensed" / f"{kind}.mp3",
                sfx_dir / f"{kind}.mp3",
            ]
            real_sfx = next((f for f in licensed_candidates if f.is_file() and f.stat().st_size > 0), None)
            if real_sfx:
                rel = real_sfx.relative_to(project_dir / "public").as_posix()
                sfx_files[kind] = rel
            else:
                destination = project_dir / "public" / "sfx" / f"{kind}.wav"
                generate_procedural_sfx(kind, destination, visual_seed)
                sfx_files[kind] = f"sfx/{kind}.wav"
    audio_props["sfxFiles"] = sfx_files

    cheat_sheet_meta = None
    try:
        from orchestrator.cheat_sheet_generator import generate_cheat_sheet_content, save_cheat_sheet
        cs_data = generate_cheat_sheet_content(topic, api_keys=keys)
        save_cheat_sheet(cs_data, base_dir=project_dir.parent.parent)
        slug = cs_data.get("slug")
        cheat_sheet_meta = {
            "slug": slug,
            "keyword": cs_data.get("keyword", "DOCS"),
            "title": cs_data.get("title"),
            "url": f"/api/cheat-sheets/{slug}",
        }
        quiz_data = cs_data.get("quiz")
        if (
            video_mode == "short"
            and isinstance(quiz_data, dict)
            and quiz_data.get("question")
            and isinstance(quiz_data.get("options"), list)
            and len(quiz_data["options"]) >= 2
            and len(props_scenes) >= 2
        ):
            props_scenes[-1]["sceneType"] = "quiz"
            props_scenes[-1]["visualData"] = {
                "question": str(quiz_data["question"]).strip(),
                "options": [str(opt).strip() for opt in quiz_data["options"][:3]],
                "ctaText": "Comment A, B, or C for the answer + guide",
            }
        if slug and isinstance(youtube_metadata, dict):
            desc = str(youtube_metadata.get("description") or "").strip()
            quiz_link = f"https://krishna-656.github.io/buildwithme-guides/guides/{slug}.html#quiz"
            if quiz_link not in desc and len(desc) + len(quiz_link) + 45 <= 5000:
                youtube_metadata["description"] = (
                    f"{desc}\n\n🎯 Test yourself & see the answer: {quiz_link}"
                    if desc
                    else f"🎯 Test yourself & see the answer: {quiz_link}"
                )
    except Exception as cs_err:
        print(f"Cheat sheet generation note: {cs_err}")

    visual_palette = create_visual_palette(topic, visual_seed)
    generated_props = {
        "title": topic,
        "subtitle": "",
        "accentColor": visual_palette[0],
        "visualPalette": visual_palette,
        "visualSeed": visual_seed,
        "seed": seed,
        "visualStyle": visual_style,
        "youtubeMetadata": youtube_metadata,
        "cheatSheet": cheat_sheet_meta,
        "aspectRatio": aspect_ratio,
        "videoMode": video_mode,
        "scenes": props_scenes,
        "captions": captions,
        "audioDurationInFrames": audio_duration_in_frames,
        "audio": audio_props,
    }
    duration_in_frames = audio_duration_in_frames or sum(scene["durationInFrames"] for scene in props_scenes)
    props_path = project_dir / "generated" / "props.json"
    props_path.parent.mkdir(parents=True, exist_ok=True)
    props_path.write_text(json.dumps(generated_props, indent=2), encoding="utf-8")
    (project_dir / "src" / "generatedProps.ts").write_text(
        "import props from '../generated/props.json';\n\n"
        "export const generatedProps = props;\n"
        f"export const generatedDurationInFrames = {duration_in_frames};\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "durationInFrames": duration_in_frames,
                "durationSeconds": round(total_duration, 2),
                "scenes": len(scenes),
                "voice": generated_voice,
                "speechRate": speech_rate if not voiceover else "not applied to supplied audio",
                "speechPitch": speech_pitch if not voiceover else "not applied to supplied audio",
                "aspectRatio": aspect_ratio,
                "videoMode": video_mode,
                "visualStyle": visual_style,
                "youtubeMetadata": youtube_metadata,
                "bgm": bool(bgm),
                "sfx": bool(sfx or any(sfx_sources.values())),
                "contextualImages": contextual_image_count,
            }
        )
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate an AI script, voiceover, and scene plan")
    parser.add_argument("topic", help="Video topic")
    parser.add_argument("--project-dir", default="remotion-project")
    parser.add_argument("--voiceover", type=Path, help="Use this voiceover file instead of Edge TTS")
    parser.add_argument("--bgm", type=Path, help="Optional background music file")
    parser.add_argument("--sfx", type=Path, help="Optional sound effect played at scene transitions")
    parser.add_argument("--sfx-whoosh", type=Path, help="Optional custom whoosh WAV or audio file")
    parser.add_argument("--sfx-pop", type=Path, help="Optional custom pop WAV or audio file")
    parser.add_argument("--sfx-riser", type=Path, help="Optional custom riser WAV or audio file")
    parser.add_argument(
        "--voice",
        default=os.getenv("VOICE", os.getenv("EDGE_TTS_VOICE", DEFAULT_VOICE)),
        help=f"Voice selection (default: {DEFAULT_VOICE})",
    )
    parser.add_argument("--speech-rate", default=os.getenv("EDGE_TTS_RATE", DEFAULT_SPEECH_RATE))
    parser.add_argument("--speech-pitch", default=os.getenv("EDGE_TTS_PITCH", DEFAULT_SPEECH_PITCH))
    parser.add_argument("--speech-volume", default=os.getenv("EDGE_TTS_VOLUME", "+0%"))
    configured_models = os.getenv("GEMINI_TTS_MODELS")
    if configured_models is None:
        configured_models = os.getenv(
            "GEMINI_TTS_MODEL", ",".join(DEFAULT_GEMINI_TTS_MODELS)
        )
    parser.add_argument(
        "--gemini-tts-models",
        default=configured_models,
        help="Comma-separated Gemini TTS model fallback order",
    )
    configured_voices = os.getenv("GEMINI_TTS_VOICES")
    if configured_voices is None:
        configured_voices = ",".join(DEFAULT_GEMINI_TTS_VOICES)
    parser.add_argument(
        "--gemini-tts-voices",
        default=configured_voices,
        help="Comma-separated Gemini TTS voices to choose from randomly",
    )
    parser.add_argument(
        "--gemini-tts-voice",
        default=os.getenv("GEMINI_TTS_VOICE"),
        help="Use one Gemini TTS voice instead of randomly choosing",
    )
    parser.add_argument(
        "--aspect-ratio",
        choices=("9:16", "16:9"),
        default="9:16",
    )
    parser.add_argument(
        "--video-mode",
        choices=sorted(VIDEO_MODES),
        default="short",
        help="Generate the existing short or a 6–8 minute long-form video",
    )
    parser.add_argument(
        "--hook-style",
        choices=("curiosity", "contrarian", "secret", "story", "fomo"),
        default="curiosity",
        help="Psychological hook framework for the opening scene",
    )
    parser.add_argument(
        "--language",
        choices=("english", "telugish", "telugu", "tanglish"),
        default=os.getenv("LANGUAGE", "english"),
        help="Language for narration and script (default: english)",
    )
    parser.add_argument(
        "--elevenlabs-voice",
        default=os.getenv("ELEVENLABS_VOICE_ID", ELEVENLABS_DEFAULT_VOICE),
        help=f"ElevenLabs voice ID (default: {ELEVENLABS_DEFAULT_VOICE})",
    )
    parser.add_argument(
        "--elevenlabs-model",
        choices=sorted(ELEVENLABS_TELUGU_MODELS),
        default=os.getenv("ELEVENLABS_MODEL", ELEVENLABS_DEFAULT_MODEL),
        help=f"ElevenLabs Telugu TTS model (default: {ELEVENLABS_DEFAULT_MODEL})",
    )
    parser.add_argument("--bgm-volume", type=float, default=0.12)
    parser.add_argument("--sfx-volume", type=float, default=0.35)
    parser.add_argument(
        "--b-roll",
        choices=("all", "alternating", "hook-cta"),
        default="all",
        help="B-roll media strategy: all (every scene), alternating, or hook-cta (default: all)",
    )
    parser.add_argument(
        "--no-b-roll-video",
        action="store_true",
        help="Disable video B-roll and use still photos only",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    for name, value in (("bgm-volume", args.bgm_volume), ("sfx-volume", args.sfx_volume)):
        if not 0 <= value <= 1:
            raise ValueError(f"--{name} must be between 0 and 1")
    project_dir = Path(args.project_dir).resolve()
    if not (project_dir / "package.json").is_file():
        alt = Path("my-video-pipeline") / args.project_dir
        if (alt / "package.json").is_file():
            project_dir = alt.resolve()
        else:
            default_alt = Path(__file__).resolve().parent.parent / "remotion-project"
            if (default_alt / "package.json").is_file():
                project_dir = default_alt
    api_keys = get_gemini_api_keys(os.getenv("GEMINI_API_KEY"))
    elevenlabs_keys = get_elevenlabs_api_keys(os.getenv("ELEVENLABS_API_KEY"))
    asyncio.run(
        main_async(
            topic=args.topic,
            api_key=api_keys[0] if api_keys else None,
            project_dir=project_dir,
            voiceover=args.voiceover.resolve() if args.voiceover else None,
            bgm=args.bgm.resolve() if args.bgm else None,
            sfx=args.sfx.resolve() if args.sfx else None,
            voice=args.voice,
            speech_rate=args.speech_rate,
            speech_pitch=args.speech_pitch,
            speech_volume=args.speech_volume,
            gemini_tts_models=tuple(
                model.strip()
                for model in args.gemini_tts_models.split(",")
                if model.strip()
            ),
            gemini_tts_voice=select_gemini_tts_voice(
                args.gemini_tts_voice,
                tuple(voice.strip() for voice in args.gemini_tts_voices.split(",")),
            ),
            aspect_ratio=args.aspect_ratio,
            video_mode=args.video_mode,
            bgm_volume=args.bgm_volume,
            sfx_volume=args.sfx_volume,
            sfx_whoosh=args.sfx_whoosh.resolve() if args.sfx_whoosh else None,
            sfx_pop=args.sfx_pop.resolve() if args.sfx_pop else None,
            sfx_riser=args.sfx_riser.resolve() if args.sfx_riser else None,
            api_keys=api_keys,
            hook_style=getattr(args, "hook_style", "curiosity"),
            language=args.language,
            elevenlabs_voice=args.elevenlabs_voice,
            elevenlabs_model=args.elevenlabs_model,
            elevenlabs_api_keys=elevenlabs_keys,
            b_roll=getattr(args, "b_roll", "all"),
            prefer_video=not getattr(args, "no_b_roll_video", False),
        )
    )


if __name__ == "__main__":
    main()
