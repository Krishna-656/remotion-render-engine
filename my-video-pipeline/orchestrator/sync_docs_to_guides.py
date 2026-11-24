"""Syncs docs/ to the public Krishna-656/buildwithme-guides repository for GitHub Pages."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT / "my-video-pipeline") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "my-video-pipeline"))


def sync_docs_to_guides(
    docs_dir: Path | None = None,
    repo_url: str = "https://github.com/Krishna-656/buildwithme-guides.git",
    pat_token: str | None = None,
) -> bool:
    """Copies docs/ content to a temporary directory and force-pushes to the guides repository."""
    token = pat_token or os.getenv("GH_PAT", "").strip() or os.getenv("GITHUB_TOKEN", "").strip()
    if not token or "replace" in token:
        print("Notice: GH_PAT secret not configured. Skipping separate buildwithme-guides repo push.")
        return False

    source_dir = docs_dir or (PROJECT_ROOT / "docs")
    if not source_dir.is_dir():
        print(f"Notice: Docs directory not found at {source_dir}. Skipping sync.")
        return False

    # Check that there are actually files to sync
    files = list(source_dir.glob("**/*"))
    if not files:
        print("Notice: Docs directory is empty. Skipping sync.")
        return False

    # Prepare temporary git repository
    tmp_dir = Path(tempfile.mkdtemp(prefix="guides_sync_"))
    try:
        # Copy everything from docs/ into tmp_dir
        for item in source_dir.iterdir():
            dest = tmp_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)

        # Ensure .nojekyll exists
        (tmp_dir / ".nojekyll").touch(exist_ok=True)

        auth_url = f"https://x-access-token:{token}@github.com/Krishna-656/buildwithme-guides.git"

        # Initialize and commit
        subprocess.run(["git", "init"], cwd=tmp_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "github-actions[bot]"],
            cwd=tmp_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
            cwd=tmp_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "checkout", "-b", "main"], cwd=tmp_dir, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=tmp_dir, check=True, capture_output=True)
        commit_res = subprocess.run(
            ["git", "commit", "-m", "docs: update architecture cheat sheets and library [skip ci]"],
            cwd=tmp_dir,
            capture_output=True,
            text=True,
        )
        if commit_res.returncode != 0 and "nothing to commit" in commit_res.stdout.lower():
            print("Notice: No changes to commit in docs repository.")
            return True

        subprocess.run(["git", "remote", "add", "origin", auth_url], cwd=tmp_dir, check=True, capture_output=True)
        push_res = subprocess.run(
            ["git", "push", "-u", "origin", "main", "--force"],
            cwd=tmp_dir,
            capture_output=True,
            text=True,
        )

        if push_res.returncode == 0:
            print("Successfully synced docs to Krishna-656/buildwithme-guides!")
            return True
        else:
            print(f"Docs sync notice: {push_res.stderr.strip()}")
            return False
    except Exception as err:
        print(f"Docs sync exception: {err}")
        return False
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    sync_docs_to_guides()
