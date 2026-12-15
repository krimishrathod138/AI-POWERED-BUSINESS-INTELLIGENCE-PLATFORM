"""Publish the committed project to a Hugging Face Space (Docker SDK).

Only files tracked by git at HEAD are uploaded (via `git archive`), so .env, the local database,
uploads and virtualenvs can never be included. The Space gets deploy/container/Dockerfile and
deploy/container/SPACE_README.md (as README.md) at its root.

Note: Hugging Face requires a PRO subscription to run Docker Spaces on its free CPU hardware.

Usage (needs `pip install huggingface_hub` and a write token from https://huggingface.co/settings/tokens):
    hf auth login                      # or set HF_TOKEN in the environment
    python scripts/deploy_huggingface.py <username>/<space-name>
"""
from __future__ import annotations

import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE_FILES = ROOT / "deploy" / "container"
# The Space page shows the app in a frame on huggingface.co, so allow that origin and a cross-site cookie.
SPACE_VARIABLES = {"PORT": "7860", "FRAME_ANCESTORS": "https://huggingface.co", "REFRESH_COOKIE_SAMESITE": "none"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("space", help="<username>/<space-name>")
    p.add_argument("--git", default=os.environ.get("GIT", "git"), help="path to git")
    p.add_argument("--private", action="store_true", help="create the Space as private")
    p.add_argument("--dry-run", action="store_true", help="list the files that would be uploaded, upload nothing")
    a = p.parse_args()

    from huggingface_hub import HfApi

    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    if subprocess.run([a.git, "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                      capture_output=True, text=True, check=True).stdout.strip():
        print("Note: uncommitted changes are NOT uploaded - only the last commit is.")
    archive = subprocess.run([a.git, "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout

    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(snap, filter="data")
        shutil.rmtree(snap / ".github", ignore_errors=True)  # CI belongs to GitHub, not the Space
        shutil.copy(SPACE_FILES / "Dockerfile", snap / "Dockerfile")
        shutil.copy(SPACE_FILES / "SPACE_README.md", snap / "README.md")

        if a.dry_run:
            files = sorted(str(f.relative_to(snap)).replace("\\", "/") for f in snap.rglob("*") if f.is_file())
            print(f"{len(files)} files would be uploaded:")
            print("\n".join(files))
            return 0
        api.create_repo(a.space, repo_type="space", space_sdk="docker", private=a.private, exist_ok=True)
        for key, value in SPACE_VARIABLES.items():
            api.add_space_variable(a.space, key, value)
        api.upload_folder(repo_id=a.space, repo_type="space", folder_path=str(snap),
                          commit_message="Deploy InsightIQ", delete_patterns="*")
    print(f"Uploaded. Build progress: https://huggingface.co/spaces/{a.space}")
    print(f"App URL once built:      https://{a.space.replace('/', '-').replace('_', '-').lower()}.hf.space")
    return 0


if __name__ == "__main__":
    sys.exit(main())
