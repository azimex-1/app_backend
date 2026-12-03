"""Local-disk file storage for uploads.

Deliberately tiny and isolated: the rest of the app only calls `save_bytes`,
`open_path` and `delete`. To move to object storage (S3/Backblaze) later,
reimplement these three functions — nothing else changes.
"""

from __future__ import annotations

import os
import uuid
from datetime import date

from app.core.config import settings


def _base_dir() -> str:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    return settings.UPLOAD_DIR


def save_bytes(data: bytes, *, subdir: str, original_name: str) -> str:
    """Store `data` under <UPLOAD_DIR>/<subdir>/<YYYY-MM>/<uuid><ext>.
    Returns the storage key (path relative to UPLOAD_DIR) to persist in the DB."""
    _, ext = os.path.splitext(original_name)
    ext = ext.lower()
    month = date.today().strftime("%Y-%m")
    rel_dir = os.path.join(subdir, month)
    abs_dir = os.path.join(_base_dir(), rel_dir)
    os.makedirs(abs_dir, exist_ok=True)
    key = os.path.join(rel_dir, f"{uuid.uuid4().hex}{ext}")
    with open(os.path.join(_base_dir(), key), "wb") as fh:
        fh.write(data)
    return key


def abs_path(storage_key: str) -> str:
    """Absolute path for a stored key — for FileResponse / streaming."""
    return os.path.join(_base_dir(), storage_key)


def exists(storage_key: str) -> bool:
    return os.path.isfile(abs_path(storage_key))


def delete(storage_key: str) -> None:
    try:
        os.remove(abs_path(storage_key))
    except FileNotFoundError:
        pass