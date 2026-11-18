import argparse
import asyncio
import base64
import colorsys
import hashlib
import json
import os
import re
import subprocess
import time
import wave
from io import BytesIO
from pathlib import Path
from typing import Any

import edge_tts
import requests
from dotenv import load_dotenv


VISUAL_TYPES = {"hook", "comparison", "flow", "chart", "network", "closing"}
VISUAL_STYLES = {"cyber", "ember", "forest", "violet"}
SCENE_MOTIONS = {"rise", "slide-left", "slide-right", "zoom", "float"}
SCENE_EFFECTS = {"glow", "orbit", "ripple", "particles", "bokeh"}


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


DEFAULT_VOICE = "en-IN-PrabhatNeural"
DEFAULT_SPEECH_RATE = "+12%"
DEFAULT_SPEECH_PITCH = "+2Hz"
DEFAULT_GEMINI_TTS_MODELS = (
    "gemini-3.1-flash-tts-preview",
    "gemini-3.8-flash-lite-tts",
)
DEFAULT_GEMINI_TTS_VOICE = "Puck"
GEMINI_CONTENT_TTS_MODELS = {"gemini-3.1-flash-tts-preview"}
GEMINI_INTERACTIONS_TTS_MODELS = {
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
}
FALLBACK_SCRIPT = [
    {
        "title": "Your architecture is slowing you down?",
        "narration": "One architecture can accelerate your start—and complicate your scale.",
        "hookText": "ONE CHOICE. BIG TRADE-OFF.",
        "visualCue": "A single glowing block splits into four connected service nodes.",
        "visualType": "hook",
        "labels": ["One application", "Independent services", "Scale"],
    },
    {
        "title": "Two ways to structure a system",
        "narration": "A monolith is one deployable application. Microservices split the system into independently deployable services.",
        "visualType": "comparison",
        "labels": ["Monolith", "Microservices", "One deployable unit", "Independent services"],
    },
    {
        "title": "Trade-offs",
        "narration": "Monoliths can become difficult to maintain. Microservices introduce networking, deployment, and data consistency complexity.",
        "visualType": "chart",
        "labels": ["Operational simplicity", "Distributed complexity"],
        "values": [82, 68],
    },
    {
        "title": "Choose for your team",
        "narration": "Start with a monolith for small teams and new products. Consider microservices when independent scaling and ownership are essential.",
        "visualType": "flow",
        "labels": ["MVP or small team", "Start monolithic", "Scale needs emerge", "Split selectively"],
    },
    {
        "title": "Start simple",
        "narration": "Choose the simplest architecture that fits the product, team, and growth requirements.",
        "visualType": "closing",
        "labels": ["Product needs", "Team ownership", "Growth"],
    },
]


def create_visual_seed(topic: str, scenes: list[dict[str, Any]] | None = None) -> int:
    seed_source = topic.casefold()
    if scenes:
        content = "\n".join(
            f"{scene['title']}:{scene['narration']}" for scene in scenes
        ).casefold()
        seed_source = f"{seed_source}:{content}"
    return int.from_bytes(hashlib.sha256(seed_source.encode("utf-8")).digest()[:4], "big")


def ffmpeg_path(project_dir: Path) -> str:
    local_ffmpeg = (
        project_dir
        / "node_modules"
        / "@remotion"
        / "compositor-win32-x64-msvc"
        / "ffmpeg.exe"
    )
    return str(local_ffmpeg) if local_ffmpeg.exists() else "ffmpeg"


def ffprobe_path(project_dir: Path) -> str:
    local_ffprobe = (
        project_dir
        / "node_modules"
        / "@remotion"
        / "compositor-win32-x64-msvc"
        / "ffprobe.exe"
    )
    return str(local_ffprobe) if local_ffprobe.exists() else "ffprobe"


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
    hook_text = scene.get("hookText", "")
    visual_cue = scene.get("visualCue", "")
    motion = scene.get("motion")
    if not isinstance(motion, str) or motion not in SCENE_MOTIONS:
        motion = sorted(SCENE_MOTIONS)[index % len(SCENE_MOTIONS)]
    effect = scene.get("effect")
    if not isinstance(effect, str) or effect not in SCENE_EFFECTS:
        effect = sorted(SCENE_EFFECTS)[index % len(SCENE_EFFECTS)]
    return {
        "title": title.strip()[:90],
        "narration": narration.strip(),
        "visualType": visual_type,
        "labels": labels,
        "values": numeric_values[:4],
        "hookText": hook_text.strip()[:42] if isinstance(hook_text, str) else "",
        "visualCue": visual_cue.strip()[:140] if isinstance(visual_cue, str) else "",
        "motion": motion,
        "effect": effect,
    }


def ensure_scene_motion_variety(scenes: list[dict[str, Any]], seed: int = 0) -> None:
    for field, options in (("motion", sorted(SCENE_MOTIONS)), ("effect", sorted(SCENE_EFFECTS))):
        used: set[str] = set()
        for index, scene in enumerate(scenes):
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
    }


def generate_script(topic: str, api_key: str) -> tuple[list[dict[str, Any]], str, dict[str, Any]]:
    prompt = f"""
Create a concise narrated explainer about: {topic}

Return only valid JSON as an object with:
- "visualStyle": one art direction chosen to fit the topic: "cyber", "ember", "forest", or "violet"
- "scenes": an array of exactly 5 scenes, in story order
- "youtubeMetadata": an object with:
  - "title": compelling, accurate, searchable YouTube title under 100 characters
  - "description": informative, natural YouTube description under 4500 characters
  - "hashtags": an array of 3 relevant hashtags, without the # character
  - "tags": an array of 8 to 15 relevant search tags/keyword phrases
Use the topic and actual script to choose SEO keywords. Avoid keyword stuffing,
unverified claims, misleading clickbait, and duplicate tags. Keep the title
readable and specific to the topic. The description should summarize the video,
include relevant search phrases naturally, and end with the hashtags.
Style guidance: cyber is electric and technical; ember is warm and cinematic;
forest is organic and natural; violet is imaginative and artistic. Choose the
style that best fits this specific topic, not a random style.
Every scene must contain:
- "title": short heading (maximum 7 words)
- "narration": natural spoken sentence(s), about 10 to 18 words
- "visualType": one of "hook", "comparison", "flow", "chart", "network", "closing"
- "motion": one of "rise", "slide-left", "slide-right", "zoom", or "float"
- "effect": one of "glow", "orbit", "ripple", "particles", or "bokeh"
- "labels": 2 to 4 short visual labels, not sentences
- "values": optional array of numbers from 1 to 100, used only for a chart
Choose a different motion and effect for each scene. Match them to the scene's
meaning and visual type, while keeping all scenes within the single video-wide
visualStyle and palette.

The FIRST scene is a special opening hook and must contain:
- "visualType": "hook"
- "narration": a natural, surprising or curiosity-building spoken hook of 6 to 10 words
- "hookText": a concise on-screen phrase of 2 to 5 words (not a caption)
- "visualCue": one concrete visual metaphor, maximum 15 words, suitable for animated vector graphics
- "labels": 2 to 4 short visual elements that support the metaphor

The remaining four scenes should develop the explanation and end with a useful takeaway.
Use different visual types where appropriate. Make visuals explain the narration;
do not make a text-card storyboard. Target a lively short-form video around 30 to 45 seconds.
Do not use markdown or code fences.
"""
    request_url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.1-flash-lite:generateContent"
    )
    for attempt in range(3):
        try:
            response = requests.post(
                request_url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=60,
            )
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
            continue
        if response.ok:
            break
        if response.status_code not in {500, 502, 503, 504} or attempt == 2:
            try:
                error = response.json().get("error", {})
            except ValueError:
                error = {}
            error_message = error.get("message") if isinstance(error, dict) else None
            detail = f": {error_message[:500]}" if isinstance(error_message, str) else ""
            raise RuntimeError(
                f"Gemini script request failed with HTTP {response.status_code}{detail}"
            )
        print(
            f"Gemini script request returned HTTP {response.status_code}; "
            f"retrying ({attempt + 2}/3)."
        )
        time.sleep(2**attempt)
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise ValueError("Gemini returned no script candidates")
    text = candidates[0]["content"]["parts"][0]["text"].strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    generated = json.loads(text)
    if isinstance(generated, list):
        raw_scenes = generated
        requested_style = None
        raw_youtube_metadata = None
    elif isinstance(generated, dict):
        raw_scenes = generated.get("scenes")
        requested_style = generated.get("visualStyle")
        raw_youtube_metadata = generated.get("youtubeMetadata")
    else:
        raw_scenes = None
        requested_style = None
        raw_youtube_metadata = None
    if not isinstance(raw_scenes, list) or len(raw_scenes) != 5:
        raise ValueError("Gemini must return exactly 5 scenes")
    normalized = [normalize_scene(scene, index) for index, scene in enumerate(raw_scenes)]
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
) -> str:
    provider = f"Edge TTS ({voice})"
    try:
        communicate = edge_tts.Communicate(
            text,
            voice,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )
        await communicate.save(str(output_path))
    except Exception as edge_error:
        if os.name == "nt":
            print(f"Edge TTS unavailable ({edge_error}); using the installed Windows voice.")
            provider = "Windows SAPI"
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
        elif api_key:
            model_list = ", ".join(gemini_tts_models)
            print(
                f"Edge TTS unavailable ({edge_error}); "
                f"trying Gemini TTS models in order: {model_list}."
            )
            gemini_wav_path = output_path.with_suffix(".gemini.wav")
            model_errors = []
            audio_data = None
            for gemini_tts_model in gemini_tts_models:
                try:
                    audio_data = generate_gemini_speech(
                        text=text,
                        api_key=api_key,
                        model=gemini_tts_model,
                        voice=gemini_tts_voice,
                    )
                    provider = f"Gemini TTS ({gemini_tts_model}/{gemini_tts_voice})"
                    break
                except (requests.RequestException, RuntimeError, ValueError) as gemini_error:
                    model_errors.append(f"{gemini_tts_model}: {gemini_error}")
                    print(f"Gemini TTS model {gemini_tts_model} failed: {gemini_error}")
            else:
                raise RuntimeError(
                    "Edge TTS and all configured Gemini TTS models failed. "
                    + "; ".join(model_errors)
                )
            if audio_data is None:
                raise RuntimeError("Gemini TTS completed without returning audio data")
            try:
                gemini_wav_path.write_bytes(audio_data)
                convert_audio(gemini_wav_path, output_path, project_dir)
            finally:
                gemini_wav_path.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"Edge TTS failed for voice {voice}: {edge_error}") from edge_error
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Text-to-speech did not create an audio file: {output_path}")
    return provider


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
    bgm_volume: float,
    sfx_volume: float,
) -> None:
    if api_key:
        scenes, visual_style, youtube_metadata = generate_script(topic, api_key)
    elif voiceover:
        raise ValueError("GEMINI_API_KEY is required to align a supplied voiceover with generated scenes")
    else:
        print("GEMINI_API_KEY is not set; using the built-in example script.")
        scenes = [normalize_scene(scene, index) for index, scene in enumerate(FALLBACK_SCRIPT)]
        visual_style = normalize_visual_style(None, topic)
        youtube_metadata = normalize_youtube_metadata(None, topic)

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
            api_key,
            gemini_tts_models,
            gemini_tts_voice,
        )
        total_duration = get_audio_duration_seconds(voiceover_target, project_dir)
        audio_props["voiceoverFile"] = "audio/voiceover.mp3"
        word_counts = [max(1, len(scene["narration"].split())) for scene in scenes]
        total_words = sum(word_counts)
        durations = [total_duration * count / total_words for count in word_counts]

    cursor_frames = 0
    for scene, duration in zip(scenes, durations):
        duration_frames = max(1, round(duration * 30))
        props_scenes.append(
            {
                "title": scene["title"],
                "narration": scene["narration"],
                "visualType": scene["visualType"],
                "labels": scene["labels"],
                "values": scene["values"],
                "hookText": scene["hookText"],
                "visualCue": scene["visualCue"],
                "motion": scene["motion"],
                "effect": scene["effect"],
                "audioFile": scene.get("audioFile"),
                "fromFrame": cursor_frames,
                "durationInFrames": duration_frames,
            }
        )
        cursor_frames += duration_frames

    for flag, source, name in (("bgm", bgm, "bgm.mp3"), ("sfx", sfx, "sfx.mp3")):
        if source:
            if not source.is_file():
                raise FileNotFoundError(f"{flag.upper()} file not found: {source}")
            convert_audio(source, public_dir / name, project_dir)
            audio_props[f"{flag}File"] = f"audio/{name}"

    visual_seed = create_visual_seed(topic, scenes)
    visual_palette = create_visual_palette(topic, visual_seed)
    generated_props = {
        "title": topic,
        "subtitle": "",
        "accentColor": visual_palette[0],
        "visualPalette": visual_palette,
        "visualSeed": visual_seed,
        "visualStyle": visual_style,
        "youtubeMetadata": youtube_metadata,
        "aspectRatio": aspect_ratio,
        "scenes": props_scenes,
        "audio": audio_props,
    }
    duration_in_frames = sum(scene["durationInFrames"] for scene in props_scenes)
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
                "visualStyle": visual_style,
                "youtubeMetadata": youtube_metadata,
                "bgm": bool(bgm),
                "sfx": bool(sfx),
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
    parser.add_argument(
        "--voice",
        default=os.getenv("EDGE_TTS_VOICE", DEFAULT_VOICE),
        help=f"Edge TTS voice (default: {DEFAULT_VOICE})",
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
    parser.add_argument(
        "--gemini-tts-voice",
        default=os.getenv("GEMINI_TTS_VOICE", DEFAULT_GEMINI_TTS_VOICE),
    )
    parser.add_argument(
        "--aspect-ratio",
        choices=("9:16", "16:9"),
        default="9:16",
    )
    parser.add_argument("--bgm-volume", type=float, default=0.12)
    parser.add_argument("--sfx-volume", type=float, default=0.35)
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    for name, value in (("bgm-volume", args.bgm_volume), ("sfx-volume", args.sfx_volume)):
        if not 0 <= value <= 1:
            raise ValueError(f"--{name} must be between 0 and 1")
    project_dir = Path(args.project_dir).resolve()
    asyncio.run(
        main_async(
            topic=args.topic,
            api_key=os.getenv("GEMINI_API_KEY"),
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
            gemini_tts_voice=args.gemini_tts_voice,
            aspect_ratio=args.aspect_ratio,
            bgm_volume=args.bgm_volume,
            sfx_volume=args.sfx_volume,
        )
    )


if __name__ == "__main__":
    main()
