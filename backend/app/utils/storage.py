"""Secure file storage helpers with path-traversal protection.

Layout:  <storage>/workspaces/<ws_id>/datasets/<ds_id>/original/<safe_name>
                                                      /versions/v<n>.parquet
         <storage>/workspaces/<ws_id>/reports/<report_id>.<ext>
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from app.core.config import get_settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def storage_root() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_filename(name: str, max_len: int = 120) -> str:
    name = unicodedata.normalize("NFKD", Path(name).name).encode("ascii", "ignore").decode()
    name = _SAFE.sub("_", name).strip("._") or "file"
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return name[:max_len]
    return f"{stem[: max_len - len(ext) - 1]}.{ext.lower()}"


def resolve_inside(relative: str | Path) -> Path:
    """Resolve a storage-relative path and guarantee it stays inside the storage root."""
    root = storage_root()
    p = (root / relative).resolve()
    if p != root and root not in p.parents:
        raise ValueError("Path escapes storage root")
    return p


def relative(path: Path) -> str:
    return path.resolve().relative_to(storage_root()).as_posix()


def workspace_dir(workspace_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", workspace_id):
        raise ValueError("invalid workspace id")
    return resolve_inside(f"workspaces/{workspace_id}")


def dataset_dir(workspace_id: str, dataset_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", dataset_id):
        raise ValueError("invalid dataset id")
    d = workspace_dir(workspace_id) / "datasets" / dataset_id
    (d / "original").mkdir(parents=True, exist_ok=True)
    (d / "versions").mkdir(parents=True, exist_ok=True)
    return d


def reports_dir(workspace_id: str) -> Path:
    d = workspace_dir(workspace_id) / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d
