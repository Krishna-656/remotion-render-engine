"""Automated zero-leak client for Krishna-656/pocket-tts-worker."""

from __future__ import annotations

import argparse
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from cryptography.fernet import Fernet

try:
    import certifi

    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL_CONTEXT = ssl.create_default_context()


def _gh_request(
    url: str,
    token: str,
    method: str = "GET",
    body: dict | None = None,
    accept: str = "application/vnd.github+json",
) -> tuple[int, bytes]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pocket-tts-client",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_SSL_CONTEXT) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def generate_telugu_tts(
    text: str,
    output_path: str | Path,
    voice_id: str = "v1",
    worker_repo: str | None = None,
    vault_repo: str | None = None,
    token: str | None = None,
    secret_key: str | None = None,
    poll_interval_s: int = 5,
    timeout_s: int = 300,
    cleanup_remote: bool = True,
) -> Path:
    """Encrypt text, dispatch worker, download WAV from private vault, and clean up."""
    worker_repo = worker_repo or os.environ.get("TTS_WORKER_REPO", "Krishna-656/pocket-tts-worker")
    vault_repo = vault_repo or os.environ.get("VAULT_REPO", "Krishna-656/tts-vault")
    token = token or os.environ["VAULT_PAT"]
    secret_key = secret_key or os.environ["TTS_SECRET_KEY"]

    job_id = f"job-{uuid.uuid4().hex[:12]}"
    text_enc = Fernet(secret_key.encode("utf-8")).encrypt(text.encode("utf-8")).decode("utf-8")

    dispatch_url = f"https://api.github.com/repos/{worker_repo}/dispatches"
    status, resp_body = _gh_request(
        dispatch_url,
        token,
        method="POST",
        body={
            "event_type": "generate-tts",
            "client_payload": {
                "job_id": job_id,
                "voice_id": voice_id,
                "text_enc": text_enc,
            },
        },
    )
    if status not in (200, 204):
        raise RuntimeError(f"Dispatch failed ({status}): {resp_body.decode('utf-8', 'ignore')}")

    target_asset_name = f"{job_id}.wav"
    release_url = f"https://api.github.com/repos/{vault_repo}/releases/tags/tts-outputs"
    deadline = time.monotonic() + timeout_s
    asset_id: int | None = None

    while time.monotonic() < deadline:
        code, raw = _gh_request(release_url, token)
        if code == 200:
            release = json.loads(raw.decode("utf-8"))
            for asset in release.get("assets", []):
                if asset.get("name") == target_asset_name:
                    asset_id = asset["id"]
                    break
        if asset_id is not None:
            break
        time.sleep(poll_interval_s)

    if asset_id is None:
        raise TimeoutError(f"Timed out waiting for {target_asset_name} in {vault_repo}")

    asset_url = f"https://api.github.com/repos/{vault_repo}/releases/assets/{asset_id}"
    dl_code, audio_bytes = _gh_request(asset_url, token, accept="application/octet-stream")
    if dl_code != 200:
        raise RuntimeError(f"Failed to download asset {asset_id} ({dl_code})")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio_bytes)

    if cleanup_remote:
        _gh_request(asset_url, token, method="DELETE")

    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Trigger remote Telugu TTS worker.")
    parser.add_argument("--text", required=True, help="Telugu text to synthesize.")
    parser.add_argument("--voice", default="v1", help="Voice ID in tts-vault (v1-v5).")
    parser.add_argument("--output", default="output.wav", help="Local output WAV path.")
    args = parser.parse_args()

    out = generate_telugu_tts(text=args.text, output_path=args.output, voice_id=args.voice)
    print(f"Saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
