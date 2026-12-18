import base64
import importlib
import sys
import types
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


def _load_server_module():
    if "torch" not in sys.modules:
        fake_torch = types.ModuleType("torch")
        fake_torch.float16 = "float16"
        fake_torch.bfloat16 = "bfloat16"
        fake_torch.float32 = "float32"
        fake_torch.dtype = object
        fake_torch.cuda = types.SimpleNamespace(is_available=lambda: False)
        sys.modules["torch"] = fake_torch

    if "soundfile" not in sys.modules:
        sys.modules["soundfile"] = types.ModuleType("soundfile")

    import server

    return importlib.reload(server)


def test_sanitize_voice_id_blocks_path_traversal():
    server = _load_server_module()
    assert server._sanitize_voice_id("channel_a") == "channel_a"
    assert server._sanitize_voice_id("  telugu-host_1 ") == "telugu-host_1"
    assert server._sanitize_voice_id("audio (2)") == "audio (2)"

    for bad in ("", "../secret", "a/b", "a\\b", "voice.wav", "voice;rm"):
        with pytest.raises(HTTPException) as exc:
            server._sanitize_voice_id(bad)
        assert exc.value.status_code == 400


def test_resolve_voice_reference_supports_bom_and_extensions(tmp_path, monkeypatch):
    server = _load_server_module()
    monkeypatch.setattr(server, "VOICES_DIR", tmp_path)

    (tmp_path / "channel_a.mp3").write_bytes(b"fake-mp3")
    # Write UTF-8 with BOM (common from Windows Notepad)
    (tmp_path / "channel_a.txt").write_bytes(b"\xef\xbb\xbf" + "నమస్కారం".encode("utf-8"))

    path, text, temp_path = server._resolve_voice_reference("channel_a", None, None)
    assert path == str(tmp_path / "channel_a.mp3")
    assert text == "నమస్కారం"
    assert temp_path is None


def test_resolve_voice_reference_rejects_bad_base64():
    server = _load_server_module()
    with pytest.raises(HTTPException) as exc:
        server._resolve_voice_reference(None, "not-valid-base64!!!", None)
    assert exc.value.status_code == 400


def test_resolve_voice_reference_decodes_valid_base64():
    server = _load_server_module()
    b64 = base64.b64encode(b"RIFFdemo").decode("ascii")
    path, text, temp_path = server._resolve_voice_reference(None, b64, "hello")
    try:
        assert temp_path is not None and temp_path.exists()
        assert Path(path).read_bytes() == b"RIFFdemo"
        assert text == "hello"
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def test_list_voices_endpoint_handles_missing_and_populated_dir(tmp_path, monkeypatch):
    server = _load_server_module()
    missing_dir = tmp_path / "does_not_exist"
    monkeypatch.setattr(server, "VOICES_DIR", missing_dir)

    client = TestClient(server.app)
    resp = client.get("/voices")
    assert resp.status_code == 200
    assert resp.json()["voices"] == []

    voices_dir = tmp_path / "omnivoice_voices"
    voices_dir.mkdir()
    (voices_dir / "channel_a.wav").write_bytes(b"wav")
    (voices_dir / "channel_a.txt").write_text("transcript a", encoding="utf-8")
    (voices_dir / "channel_b.WAV").write_bytes(b"wav")
    (voices_dir / "notes.pdf").write_bytes(b"ignore")

    monkeypatch.setattr(server, "VOICES_DIR", voices_dir)
    resp = client.get("/voices")
    assert resp.status_code == 200
    assert resp.json()["voices"] == [
        {"voice_id": "channel_a", "file": "channel_a.wav", "has_transcript": True},
        {"voice_id": "channel_b", "file": "channel_b.WAV", "has_transcript": False},
    ]
