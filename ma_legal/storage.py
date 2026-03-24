from __future__ import annotations

import json
import uuid
from pathlib import Path

from .config import blobs_dir, data_dir
from .crypto import decrypt_bytes, encrypt_bytes


def ensure_storage() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    blobs_dir().mkdir(parents=True, exist_ok=True)


def _blob_path(blob_id: str) -> Path:
    return blobs_dir() / f"{blob_id}.json"


def save_blob(*, data: bytes, filename: str, mime_type: str, kind: str) -> str:
    ensure_storage()
    blob_id = f"{kind}_{uuid.uuid4()}"
    payload = {
        "id": blob_id,
        "filename": filename,
        "mime_type": mime_type,
        "kind": kind,
        "ciphertext": encrypt_bytes(data).decode("utf-8"),
    }
    _blob_path(blob_id).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return blob_id


def load_blob(blob_id: str) -> dict | None:
    path = _blob_path(blob_id)
    if not path.exists():
        return None

    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "id": payload["id"],
        "filename": payload["filename"],
        "mime_type": payload["mime_type"],
        "kind": payload["kind"],
        "data": decrypt_bytes(payload["ciphertext"].encode("utf-8")),
    }
