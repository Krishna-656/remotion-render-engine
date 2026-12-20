import io
import json
import tarfile
from pathlib import Path

from cryptography.fernet import Fernet

from remote_render import build_render_bundle, decrypt_bytes, encrypt_bytes


def test_encrypted_render_bundle_roundtrip(tmp_path: Path) -> None:
    proj = tmp_path / "remotion-project"
    (proj / "generated").mkdir(parents=True)
    (proj / "public" / "audio").mkdir(parents=True)
    (proj / "src" / "components" / "generated").mkdir(parents=True)

    (proj / "generated" / "props.json").write_text('{"scenes": []}', encoding="utf-8")
    (proj / "public" / "audio" / "voice.wav").write_bytes(b"RIFFtest")
    (proj / "src" / "components" / "generated" / "Scene_1.tsx").write_text("export const Scene_1 = () => null;", encoding="utf-8")

    meta = {"aspect_ratio": "9:16", "upload_to_youtube": "true", "youtube_title": "Test"}
    raw_tar = build_render_bundle(proj, meta)
    key = Fernet.generate_key().decode("utf-8")

    enc = encrypt_bytes(raw_tar, key)
    assert b"RIFFtest" not in enc
    assert b"youtube_title" not in enc

    dec = decrypt_bytes(enc, key)
    names = set()
    extracted_meta = {}
    with tarfile.open(fileobj=io.BytesIO(dec), mode="r:gz") as tar:
        for m in tar.getmembers():
            names.add(m.name)
            if m.name == "finalize_meta.json":
                f = tar.extractfile(m)
                assert f is not None
                extracted_meta = json.loads(f.read().decode("utf-8"))

    assert "generated/props.json" in names
    assert "public/audio/voice.wav" in names
    assert "src/components/generated/Scene_1.tsx" in names
    assert "finalize_meta.json" in names
    assert extracted_meta == meta
