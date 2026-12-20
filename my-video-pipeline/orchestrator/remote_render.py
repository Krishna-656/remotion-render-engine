"""Zero-leak encrypted bundle packer/unpacker for remote Remotion rendering."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import tarfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet


def _fernet(secret_key: str | None = None) -> Fernet:
    key = (secret_key or os.environ.get("RENDER_SECRET_KEY", "")).strip()
    if not key:
        raise RuntimeError("Missing RENDER_SECRET_KEY environment variable.")
    return Fernet(key.encode("utf-8"))


def encrypt_bytes(data: bytes, secret_key: str | None = None) -> bytes:
    return _fernet(secret_key).encrypt(data)


def decrypt_bytes(data: bytes, secret_key: str | None = None) -> bytes:
    return _fernet(secret_key).decrypt(data)


def build_render_bundle(project_dir: Path, finalize_meta: dict[str, Any]) -> bytes:
    """Pack props, public media, dynamic scenes, thumbnail, and finalize metadata into a tar.gz."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in ("generated/props.json", "out/thumbnail.jpg"):
            candidate = project_dir / rel
            if candidate.is_file():
                tar.add(candidate, arcname=rel)

        for folder_rel in ("public", "src/components/generated"):
            folder = project_dir / folder_rel
            if folder.is_dir():
                for file_path in sorted(folder.rglob("*")):
                    if file_path.is_file():
                        arc = file_path.relative_to(project_dir).as_posix()
                        tar.add(file_path, arcname=arc)

        meta_bytes = json.dumps(finalize_meta, ensure_ascii=False).encode("utf-8")
        info = tarfile.TarInfo(name="finalize_meta.json")
        info.size = len(meta_bytes)
        tar.addfile(info, io.BytesIO(meta_bytes))

    return buf.getvalue()


def _gh_dispatch(worker_repo: str, token: str, job_id: str, aspect_ratio: str) -> None:
    url = f"https://api.github.com/repos/{worker_repo}/dispatches"
    body = json.dumps({
        "event_type": "render-video",
        "client_payload": {
            "job_id": job_id,
            "aspect_ratio": aspect_ratio,
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "remotion-remote-render",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status not in (200, 204):
                raise RuntimeError(f"Worker dispatch failed with HTTP {resp.status}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Worker dispatch failed ({exc.code}): {exc.read().decode('utf-8', 'ignore')}") from exc


def _run_gh(args: list[str], token: str) -> None:
    env = dict(os.environ)
    env["GH_TOKEN"] = token
    subprocess.run(["gh", *args], env=env, check=True)


def pack_and_dispatch(
    project_dir: Path,
    finalize_meta: dict[str, Any],
    worker_repo: str,
    vault_repo: str,
    token: str,
    secret_key: str,
) -> str:
    job_id = f"r-{uuid.uuid4().hex[:12]}"
    bundle_gz = build_render_bundle(project_dir, finalize_meta)
    bundle_enc = encrypt_bytes(bundle_gz, secret_key)

    enc_path = Path(f"/tmp/{job_id}-bundle.tar.gz.enc")
    enc_path.write_bytes(bundle_enc)
    try:
        check = subprocess.run(
            ["gh", "release", "view", "render-jobs", "--repo", vault_repo],
            env={**os.environ, "GH_TOKEN": token},
            capture_output=True,
        )
        if check.returncode != 0:
            _run_gh(
                ["release", "create", "render-jobs", "--repo", vault_repo, "--title", "Render Jobs", "--notes", "Encrypted remote render bundles"],
                token,
            )
        _run_gh(["release", "upload", "render-jobs", str(enc_path), "--repo", vault_repo, "--clobber"], token)
    finally:
        enc_path.unlink(missing_ok=True)

    aspect_ratio = str(finalize_meta.get("aspect_ratio", "9:16"))
    _gh_dispatch(worker_repo, token, job_id, aspect_ratio)
    return job_id


def download_and_unpack(
    job_id: str,
    project_dir: Path,
    vault_repo: str,
    token: str,
    secret_key: str,
    cleanup_remote: bool = True,
) -> dict[str, Any]:
    bundle_enc_name = f"{job_id}-bundle.tar.gz.enc"
    video_enc_name = f"{job_id}-video.mp4.enc"
    tmp_dir = Path("/tmp")

    _run_gh(["release", "download", "render-jobs", "--repo", vault_repo, "--pattern", bundle_enc_name, "--dir", str(tmp_dir), "--clobber"], token)
    _run_gh(["release", "download", "render-jobs", "--repo", vault_repo, "--pattern", video_enc_name, "--dir", str(tmp_dir), "--clobber"], token)

    bundle_enc_path = tmp_dir / bundle_enc_name
    video_enc_path = tmp_dir / video_enc_name

    try:
        bundle_gz = decrypt_bytes(bundle_enc_path.read_bytes(), secret_key)
        finalize_meta: dict[str, Any] = {}
        with tarfile.open(fileobj=io.BytesIO(bundle_gz), mode="r:gz") as tar:
            for member in tar.getmembers():
                if member.name == "finalize_meta.json":
                    f = tar.extractfile(member)
                    if f:
                        finalize_meta = json.loads(f.read().decode("utf-8"))
                elif member.name in ("generated/props.json", "out/thumbnail.jpg"):
                    f = tar.extractfile(member)
                    if f:
                        dst = project_dir / member.name
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        dst.write_bytes(f.read())

        video_bytes = decrypt_bytes(video_enc_path.read_bytes(), secret_key)
        video_out = project_dir / "out" / "video.mp4"
        video_out.parent.mkdir(parents=True, exist_ok=True)
        video_out.write_bytes(video_bytes)
    finally:
        bundle_enc_path.unlink(missing_ok=True)
        video_enc_path.unlink(missing_ok=True)

    if cleanup_remote:
        for asset_name in (bundle_enc_name, video_enc_name):
            subprocess.run(
                ["gh", "release", "delete-asset", "render-jobs", asset_name, "--repo", vault_repo, "--yes"],
                env={**os.environ, "GH_TOKEN": token},
                check=False,
            )

    return finalize_meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Remote encrypted Remotion render helper.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack")
    p_pack.add_argument("--project-dir", required=True)
    p_pack.add_argument("--meta-json", required=True)

    p_unpack = sub.add_parser("unpack")
    p_unpack.add_argument("--project-dir", required=True)
    p_unpack.add_argument("--job-id", required=True)
    p_unpack.add_argument("--out-meta", required=True)

    args = parser.parse_args()
    vault_repo = os.environ.get("VAULT_REPO", "Krishna-656/tts-vault")
    worker_repo = os.environ.get("RENDER_WORKER_REPO", "Krishna-656/remotion-render-worker")
    token = os.environ["VAULT_PAT"]
    secret_key = os.environ["RENDER_SECRET_KEY"]

    if args.cmd == "pack":
        meta = json.loads(Path(args.meta_json).read_text(encoding="utf-8"))
        job_id = pack_and_dispatch(
            project_dir=Path(args.project_dir),
            finalize_meta=meta,
            worker_repo=worker_repo,
            vault_repo=vault_repo,
            token=token,
            secret_key=secret_key,
        )
        print(f"Dispatched remote render job: {job_id}")
        return 0

    meta = download_and_unpack(
        job_id=args.job_id,
        project_dir=Path(args.project_dir),
        vault_repo=vault_repo,
        token=token,
        secret_key=secret_key,
    )
    Path(args.out_meta).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
