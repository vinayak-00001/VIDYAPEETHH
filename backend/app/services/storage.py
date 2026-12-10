from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Protocol
import uuid


@dataclass(frozen=True)
class StoredFileResult:
    storage_key: str
    size_bytes: int
    sha256_checksum: str


class StorageBackend(Protocol):
    """Interface for storing and retrieving original PDF files."""

    def save_pdf(self, data: bytes, prefix: str = "papers") -> StoredFileResult:
        """Persist validated PDF bytes and return metadata."""

    def get_file_path(self, storage_key: str) -> Path:
        """Resolve local path for streaming a stored file."""

    def delete(self, storage_key: str) -> None:
        """Remove a stored object if cleanup is needed."""


class LocalDiskStorage:
    """Stage 1 local filesystem storage behind the StorageBackend interface."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        target = (self.base_dir / storage_key).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key path traversal detected")
        return target

    def save_pdf(self, data: bytes, prefix: str = "papers") -> StoredFileResult:
        clean_prefix = prefix.strip("/").replace("..", "")
        storage_key = f"{clean_prefix}/{uuid.uuid4().hex}.pdf"
        target_path = self._safe_resolve(storage_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)

        checksum = hashlib.sha256(data).hexdigest()
        return StoredFileResult(
            storage_key=storage_key,
            size_bytes=len(data),
            sha256_checksum=checksum,
        )

    def get_file_path(self, storage_key: str) -> Path:
        target_path = self._safe_resolve(storage_key)
        if not target_path.is_file():
            raise FileNotFoundError(f"Stored file not found: {storage_key}")
        return target_path

    def delete(self, storage_key: str) -> None:
        target_path = self._safe_resolve(storage_key)
        if target_path.is_file():
            target_path.unlink()
