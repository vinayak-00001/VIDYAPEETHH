from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import tempfile
from typing import Protocol
import uuid

import httpx

_SAFE_OBJECT_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class StorageError(RuntimeError):
    """Raised when an external storage operation fails."""


@dataclass(frozen=True)
class StoredFileResult:
    storage_key: str
    size_bytes: int
    sha256_checksum: str


class StorageBackend(Protocol):
    """Interface for storing and retrieving original PDF files."""

    def save_pdf(
        self, data: bytes, prefix: str = "papers", object_key: str | None = None
    ) -> StoredFileResult:
        """Persist validated PDF bytes and return metadata."""

    def read_bytes(self, storage_key: str) -> bytes:
        """Read full PDF bytes for a stored key."""

    @contextmanager
    def open_local_pdf(self, storage_key: str) -> Iterator[Path]:
        """Yield a readable local Path to the PDF (temporary file for remote storage)."""

    def create_signed_url(
        self,
        storage_key: str,
        expires_in: int = 60,
        download_filename: str | None = None,
    ) -> str | None:
        """Return a short-lived signed URL for remote private buckets, or None for local storage."""

    def exists(self, storage_key: str) -> bool:
        """Check whether an object currently exists in storage."""

    def delete(self, storage_key: str) -> None:
        """Remove a stored object if cleanup is needed."""


def _validate_prefix(prefix: str) -> str:
    clean_prefix = prefix.strip().strip("/")
    if clean_prefix not in {"papers", "syllabi"}:
        raise ValueError(f"Unsupported storage prefix '{prefix}'.")
    return clean_prefix


def _validate_storage_key(storage_key: str) -> tuple[str, str]:
    raw = (storage_key or "").strip()
    if not raw or raw.startswith("/") or "\\" in raw or ".." in raw or "\x00" in raw:
        raise ValueError("Invalid storage key path traversal detected.")
    parts = [p for p in raw.split("/") if p]
    if len(parts) < 2:
        raise ValueError("Invalid storage key format.")
    prefix = _validate_prefix(parts[0])
    rel_parts = parts[1:]
    for seg in rel_parts:
        if not _SAFE_OBJECT_SEGMENT_RE.fullmatch(seg) or seg in {".", ".."}:
            raise ValueError("Invalid characters in storage key.")
    return prefix, "/".join(rel_parts)


class LocalDiskStorage:
    """Stage 1 local filesystem storage behind the StorageBackend interface."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        prefix, rel_path = _validate_storage_key(storage_key)
        target = (self.base_dir / prefix / rel_path).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key path traversal detected")
        return target

    def save_pdf(
        self, data: bytes, prefix: str = "papers", object_key: str | None = None
    ) -> StoredFileResult:
        if object_key is not None:
            checked_prefix, rel_path = _validate_storage_key(object_key)
            storage_key = f"{checked_prefix}/{rel_path}"
        else:
            clean_prefix = _validate_prefix(prefix)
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

    def read_bytes(self, storage_key: str) -> bytes:
        return self.get_file_path(storage_key).read_bytes()

    @contextmanager
    def open_local_pdf(self, storage_key: str) -> Iterator[Path]:
        yield self.get_file_path(storage_key)

    def create_signed_url(
        self,
        storage_key: str,
        expires_in: int = 60,
        download_filename: str | None = None,
    ) -> str | None:
        return None

    def exists(self, storage_key: str) -> bool:
        try:
            return self._safe_resolve(storage_key).is_file()
        except ValueError:
            return False

    def delete(self, storage_key: str) -> None:
        target_path = self._safe_resolve(storage_key)
        if target_path.is_file():
            target_path.unlink()


class SupabaseStorage:
    """Private-bucket Supabase Storage provider accessed strictly with backend service credentials."""

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        papers_bucket: str = "pyq-papers",
        syllabi_bucket: str = "syllabi",
        timeout_seconds: float = 30.0,
        http_transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.supabase_url = supabase_url.strip().rstrip("/")
        self._service_role_key = service_role_key.strip()
        if not self.supabase_url.startswith("https://"):
            raise ValueError("SUPABASE_URL must start with https://.")
        if not self._service_role_key:
            raise ValueError("SUPABASE_SERVICE_ROLE_KEY is required for SupabaseStorage.")

        self.bucket_by_prefix = {
            "papers": papers_bucket.strip(),
            "syllabi": syllabi_bucket.strip(),
        }
        self.timeout_seconds = timeout_seconds
        self._http_transport = http_transport

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"apikey": self._service_role_key}
        # Legacy JWT service-role keys start with "eyJ" (base64-encoded JWT header).
        # New sb_secret_... keys are opaque secrets and must NOT be sent as Bearer tokens.
        if self._service_role_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {self._service_role_key}"
        if extra:
            headers.update(extra)
        return headers

    def _resolve_bucket_and_object(self, storage_key: str) -> tuple[str, str, str]:
        prefix, rel_path = _validate_storage_key(storage_key)
        bucket = self.bucket_by_prefix.get(prefix)
        if not bucket:
            raise ValueError(f"No bucket configured for storage prefix '{prefix}'.")
        return bucket, rel_path, f"{prefix}/{rel_path}"

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=self.timeout_seconds,
            transport=self._http_transport,
        )

    def save_pdf(
        self, data: bytes, prefix: str = "papers", object_key: str | None = None
    ) -> StoredFileResult:
        if object_key is not None:
            bucket, rel_path, canonical_key = self._resolve_bucket_and_object(object_key)
        else:
            clean_prefix = _validate_prefix(prefix)
            canonical_key = f"{clean_prefix}/{uuid.uuid4().hex}.pdf"
            bucket, rel_path, canonical_key = self._resolve_bucket_and_object(canonical_key)

        upload_url = f"{self.supabase_url}/storage/v1/object/{bucket}/{rel_path}"
        headers = self._auth_headers(
            {
                "Content-Type": "application/pdf",
                "x-upsert": "false",
            }
        )
        try:
            with self._client() as client:
                resp = client.post(upload_url, headers=headers, content=data)
        except httpx.HTTPError as exc:
            raise StorageError("Failed to upload PDF to remote object storage.") from exc

        if resp.status_code not in (200, 201):
            raise StorageError(
                f"Remote object storage rejected PDF upload (status {resp.status_code})."
            )

        checksum = hashlib.sha256(data).hexdigest()
        return StoredFileResult(
            storage_key=canonical_key,
            size_bytes=len(data),
            sha256_checksum=checksum,
        )

    def read_bytes(self, storage_key: str) -> bytes:
        bucket, rel_path, _ = self._resolve_bucket_and_object(storage_key)
        url = f"{self.supabase_url}/storage/v1/object/authenticated/{bucket}/{rel_path}"
        try:
            with self._client() as client:
                resp = client.get(url, headers=self._auth_headers())
        except httpx.HTTPError as exc:
            raise StorageError("Failed to read PDF from remote object storage.") from exc

        if resp.status_code in (400, 404):
            raise FileNotFoundError(f"Stored file not found: {storage_key}")
        if resp.status_code != 200:
            raise StorageError(
                f"Remote object storage read failed (status {resp.status_code})."
            )
        return resp.content

    @contextmanager
    def open_local_pdf(self, storage_key: str) -> Iterator[Path]:
        data = self.read_bytes(storage_key)
        fd, tmp_name = tempfile.mkstemp(suffix=".pdf", prefix="vidyapeethh_")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            yield tmp_path
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def exists(self, storage_key: str) -> bool:
        bucket, rel_path, _ = self._resolve_bucket_and_object(storage_key)
        url = f"{self.supabase_url}/storage/v1/object/authenticated/{bucket}/{rel_path}"
        try:
            with self._client() as client:
                resp = client.head(url, headers=self._auth_headers())
        except httpx.HTTPError:
            return False
        return resp.status_code == 200

    def create_signed_url(
        self,
        storage_key: str,
        expires_in: int = 60,
        download_filename: str | None = None,
    ) -> str:
        bucket, rel_path, _ = self._resolve_bucket_and_object(storage_key)
        ttl = max(10, min(int(expires_in), 3600))
        sign_url = f"{self.supabase_url}/storage/v1/object/sign/{bucket}/{rel_path}"
        try:
            with self._client() as client:
                resp = client.post(
                    sign_url,
                    headers=self._auth_headers({"Content-Type": "application/json"}),
                    json={"expiresIn": ttl},
                )
        except httpx.HTTPError as exc:
            raise StorageError("Failed to generate signed URL for private PDF.") from exc

        if resp.status_code in (400, 404):
            raise FileNotFoundError(f"Stored file not found: {storage_key}")
        if resp.status_code != 200:
            raise StorageError(
                f"Failed to generate signed URL (status {resp.status_code})."
            )

        body = resp.json()
        raw_signed = str(body.get("signedURL") or body.get("signedUrl") or "").strip()
        if not raw_signed:
            raise StorageError("Remote storage did not return a signed URL.")

        if raw_signed.startswith("https://"):
            full_url = raw_signed
        elif raw_signed.startswith("/storage/v1/"):
            full_url = f"{self.supabase_url}{raw_signed}"
        elif raw_signed.startswith("/"):
            full_url = f"{self.supabase_url}/storage/v1{raw_signed}"
        else:
            full_url = f"{self.supabase_url}/storage/v1/{raw_signed}"

        if download_filename:
            sep = "&" if "?" in full_url else "?"
            safe_dl = re.sub(r"[^A-Za-z0-9._-]", "_", download_filename)[:120]
            full_url = f"{full_url}{sep}download={safe_dl}"
        return full_url

    def delete(self, storage_key: str) -> None:
        bucket, rel_path, _ = self._resolve_bucket_and_object(storage_key)
        delete_url = f"{self.supabase_url}/storage/v1/object/{bucket}"
        try:
            with self._client() as client:
                resp = client.request(
                    "DELETE",
                    delete_url,
                    headers=self._auth_headers({"Content-Type": "application/json"}),
                    json={"prefixes": [rel_path]},
                )
        except httpx.HTTPError as exc:
            raise StorageError("Failed to delete object from remote storage.") from exc

        if resp.status_code not in (200, 204, 404):
            raise StorageError(
                f"Remote object storage deletion failed (status {resp.status_code})."
            )
