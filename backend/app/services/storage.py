"""Secure encrypted audio storage service (S3-compatible interface + encrypted local store)."""

import os
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.core.security import decrypt_bytes, encrypt_bytes

settings = get_settings()


class AudioStorageService:
    """Stores and retrieves audio files encrypted at rest."""

    def __init__(self, base_path: Optional[str] = None) -> None:
        self.base_path = Path(base_path or settings.LOCAL_STORAGE_PATH)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve_path(self, key: str) -> Path:
        safe_key = key.lstrip("/").replace("..", "_")
        target = (self.base_path / f"{safe_key}.enc").resolve()
        if not str(target).startswith(str(self.base_path.resolve())):
            raise ValueError("Invalid storage key")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def save_encrypted(self, key: str, data: bytes) -> str:
        target = self._resolve_path(key)
        encrypted = encrypt_bytes(data)
        target.write_bytes(encrypted)
        return key

    def load_decrypted(self, key: str) -> bytes:
        target = self._resolve_path(key)
        if not target.exists():
            raise FileNotFoundError(f"Audio object not found: {key}")
        return decrypt_bytes(target.read_bytes())

    def delete_object(self, key: str) -> bool:
        target = self._resolve_path(key)
        if target.exists():
            os.remove(target)
            return True
        return False


audio_storage = AudioStorageService()
