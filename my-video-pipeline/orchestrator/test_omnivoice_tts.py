import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from generate_content import (
    create_voiceover,
    generate_omnivoice_speech,
    is_gemini_voice,
    is_omnivoice_voice,
    parse_omnivoice_spec,
)


def test_is_omnivoice_voice_and_gemini_exclusion():
    assert is_omnivoice_voice("omnivoice") is True
    assert is_omnivoice_voice("OmniVoice:telugu_host") is True
    assert is_omnivoice_voice("omnivoice:instruct:warm male") is True
    assert is_omnivoice_voice("Sadaltager") is False
    assert is_omnivoice_voice(None) is False

    # OmniVoice specs must not be misclassified as Gemini voices
    assert is_gemini_voice("omnivoice") is False
    assert is_gemini_voice("omnivoice:telugu_host") is False


def test_parse_omnivoice_spec():
    assert parse_omnivoice_spec("omnivoice") == (None, None)
    assert parse_omnivoice_spec("omnivoice:telugu_host") == ("telugu_host", None)
    assert parse_omnivoice_spec("omnivoice:instruct:calm female, clear pace") == (
        None,
        "calm female, clear pace",
    )
    assert parse_omnivoice_spec("Sadaltager") == (None, None)


def test_generate_omnivoice_speech_requires_url(monkeypatch):
    monkeypatch.delenv("OMNIVOICE_API_URL", raising=False)
    with pytest.raises(ValueError, match="OMNIVOICE_API_URL"):
        generate_omnivoice_speech("నమస్కారం")


def test_generate_omnivoice_speech_posts_payload_and_token(monkeypatch):
    monkeypatch.setenv("OMNIVOICE_API_URL", "https://demo.trycloudflare.com/")
    monkeypatch.setenv("OMNIVOICE_API_TOKEN", "secret-123")

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.content = b"RIFF....WAVEfmt "

    with patch("generate_content.requests.post", return_value=fake_resp) as mock_post:
        audio = generate_omnivoice_speech(
            text="నమస్కారం, ఇది టెస్ట్",
            voice_id="telugu_host",
            language="Telugu",
        )

    assert audio == b"RIFF....WAVEfmt "
    mock_post.assert_called_once()
    call_args = mock_post.call_args
    assert call_args.args[0] == "https://demo.trycloudflare.com/synthesize"
    assert call_args.kwargs["headers"]["Authorization"] == "Bearer secret-123"
    assert call_args.kwargs["json"]["voice_id"] == "telugu_host"
    assert call_args.kwargs["json"]["language"] == "Telugu"


def test_create_voiceover_uses_omnivoice_and_converts(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIVOICE_API_URL", "https://demo.trycloudflare.com")
    out_mp3 = tmp_path / "voice.mp3"

    def fake_convert(src: Path, dst: Path, _proj: Path):
        assert src.exists()
        dst.write_bytes(b"mp3-bytes")

    with (
        patch("generate_content.generate_omnivoice_speech", return_value=b"wav-bytes") as mock_gen,
        patch("generate_content.convert_audio", side_effect=fake_convert),
    ):
        provider = asyncio.run(
            create_voiceover(
                text="హలో ప్రపంచం",
                output_path=out_mp3,
                voice="omnivoice:telugu_host",
                project_dir=tmp_path,
                rate="+0%",
                pitch="+0Hz",
                volume="+0%",
                api_key=None,
                gemini_tts_models=("gemini-3.1-flash-tts-preview",),
                gemini_tts_voice="Sadaltager",
                language="telugu",
            )
        )

    assert provider == "OmniVoice TTS (telugu_host)"
    assert out_mp3.read_bytes() == b"mp3-bytes"
    assert not out_mp3.with_suffix(".omnivoice.wav").exists()
    mock_gen.assert_called_once()


def test_create_voiceover_falls_back_when_omnivoice_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIVOICE_API_URL", "https://down.trycloudflare.com")
    out_mp3 = tmp_path / "voice.mp3"

    async def fake_edge(text, output_path, voice, *_args):
        output_path.write_bytes(b"edge-bytes")
        return f"Edge TTS ({voice})"

    with (
        patch("generate_content.generate_omnivoice_speech", side_effect=RuntimeError("timeout")),
        patch("generate_content._synthesize_edge_tts", side_effect=fake_edge),
    ):
        provider = asyncio.run(
            create_voiceover(
                text="హలో",
                output_path=out_mp3,
                voice="omnivoice:telugu_host",
                project_dir=tmp_path,
                rate="+0%",
                pitch="+0Hz",
                volume="+0%",
                api_key=None,
                gemini_tts_models=("gemini-3.1-flash-tts-preview",),
                gemini_tts_voice="Sadaltager",
                elevenlabs_api_keys=[],
                language="telugu",
            )
        )

    assert provider.startswith("Edge TTS")
    assert out_mp3.read_bytes() == b"edge-bytes"
