from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet

from .config import encryption_key_source


def _fernet() -> Fernet:
    digest = hashlib.sha256(encryption_key_source().encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_bytes(payload: bytes) -> bytes:
    return _fernet().encrypt(payload)


def decrypt_bytes(payload: bytes) -> bytes:
    return _fernet().decrypt(payload)
