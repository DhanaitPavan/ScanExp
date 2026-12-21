from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from pathlib import Path
import re
from typing import Protocol

from fastapi import status

from app.core.config import Settings
from app.core.errors import ProblemError

ALLOWED_CONTENT_TYPES: dict[str, tuple[str, ...]] = {
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "image/webp": (".webp",),
}

ALLOWED_EXTENSIONS = {ext for exts in ALLOWED_CONTENT_TYPES.values() for ext in exts}
SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal characters and restrict to safe ASCII characters."""
    base = Path(filename).name.strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return "label-image"
    return cleaned[:180]


def validate_image_metadata(
    *,
    filename: str,
    content_type: str,
    size: int,
    sha256: str,
    max_bytes: int,
) -> tuple[str, str, str]:
    """Validate upload metadata before issuing an upload target.

    Returns normalized (safe_filename, normalized_content_type, normalized_sha256).
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    norm_type = content_type.split(";", 1)[0].strip().lower()

    if norm_type not in ALLOWED_CONTENT_TYPES:
        raise ProblemError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            title="Unsupported image media type",
            detail="Allowed formats are JPEG, PNG, and WebP.",
            code="unsupported_media_type",
        )

    if ext and ext not in ALLOWED_EXTENSIONS:
        raise ProblemError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            title="Unsupported file extension",
            detail=f"File extension '{ext}' is not allowed for label images.",
            code="unsupported_extension",
        )

    if ext and ext not in ALLOWED_CONTENT_TYPES[norm_type]:
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="File extension does not match content type",
            detail=f"Extension '{ext}' does not match declared content type '{norm_type}'.",
            code="content_type_mismatch",
        )

    if size <= 0 or size > max_bytes:
        raise ProblemError(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            title="Image file too large",
            detail=f"Each image must be between 1 byte and {max_bytes} bytes.",
            code="file_too_large",
        )

    norm_sha = sha256.strip().lower()
    if not SHA256_HEX_RE.match(norm_sha):
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Invalid SHA-256 digest",
            detail="Expected a 64-character hexadecimal SHA-256 checksum.",
            code="invalid_sha256",
        )

    return safe_name, norm_type, norm_sha


def sniff_image_content_type(data: bytes) -> str | None:
    """Detect image MIME type from magic bytes without executing external parsers."""
    if len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp":
        brand = data[8:12].lower()
        if brand in {b"heic", b"heix", b"hevc", b"hevx"}:
            return "image/heic"
        if brand in {b"mif1", b"msf1", b"heif"}:
            return "image/heif"
    return None


def validate_uploaded_bytes(
    *,
    data: bytes,
    declared_content_type: str,
    expected_size: int,
    expected_sha256: str,
    max_bytes: int,
) -> str:
    """Verify actual uploaded bytes match declared size, SHA-256 checksum, and magic bytes."""
    actual_size = len(data)
    if actual_size <= 0 or actual_size > max_bytes:
        raise ProblemError(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            title="Uploaded image exceeds limit",
            detail=f"Image must be between 1 byte and {max_bytes} bytes.",
            code="file_too_large",
        )

    if actual_size != expected_size:
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Uploaded file size mismatch",
            detail="Uploaded byte length does not match the registered file size.",
            code="size_mismatch",
        )

    actual_sha = hashlib.sha256(data).hexdigest()
    if not hmac.compare_digest(actual_sha, expected_sha256.lower()):
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Checksum verification failed",
            detail="Uploaded image SHA-256 digest does not match the registered checksum.",
            code="checksum_mismatch",
        )

    detected_type = sniff_image_content_type(data)
    if detected_type is None:
        raise ProblemError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            title="Invalid image file",
            detail="Uploaded file content is not a supported image format.",
            code="invalid_image_signature",
        )

    compatible = (
        detected_type == declared_content_type
        or {detected_type, declared_content_type} == {"image/heic", "image/heif"}
    )
    if not compatible:
        raise ProblemError(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            title="Declared image type mismatch",
            detail=f"File content detected as '{detected_type}', expected '{declared_content_type}'.",
            code="signature_mismatch",
        )

    return actual_sha


def sign_upload_token(
    *,
    storage_key: str,
    image_id: str,
    expires_at_epoch: int,
    secret_key: str,
) -> str:
    payload = f"{image_id}:{storage_key}:{expires_at_epoch}".encode("utf-8")
    return hmac.new(secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_upload_token(
    *,
    token: str,
    storage_key: str,
    image_id: str,
    expires_at_epoch: int,
    secret_key: str,
) -> bool:
    if expires_at_epoch < int(datetime.now(timezone.utc).timestamp()):
        return False
    expected = sign_upload_token(
        storage_key=storage_key,
        image_id=image_id,
        expires_at_epoch=expires_at_epoch,
        secret_key=secret_key,
    )
    return hmac.compare_digest(token, expected)


class StorageBackend(Protocol):
    def create_upload_target(
        self,
        *,
        base_url: str,
        scan_id: str,
        image_id: str,
        storage_key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> tuple[str, datetime]: ...

    def put_bytes(self, storage_key: str, data: bytes) -> None: ...

    def get_bytes(self, storage_key: str) -> bytes | None: ...

    def exists(self, storage_key: str) -> bool: ...

    def delete_object(self, storage_key: str) -> None: ...


class LocalStorageBackend:
    """Development storage backend with HMAC-signed direct PUT URLs.

    Stores files privately outside any public static directory.
    """

    def __init__(self, settings: Settings) -> None:
        self._root = Path(settings.local_storage_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._secret = settings.secret_key
        self._prefix = settings.api_v1_prefix

    def _resolve_path(self, storage_key: str) -> Path:
        candidate = (self._root / storage_key).resolve()
        if not candidate.is_relative_to(self._root):
            raise ProblemError(
                status_code=status.HTTP_400_BAD_REQUEST,
                title="Invalid storage key",
                code="invalid_storage_key",
            )
        return candidate

    def create_upload_target(
        self,
        *,
        base_url: str,
        scan_id: str,
        image_id: str,
        storage_key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> tuple[str, datetime]:
        expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
        exp_epoch = int(expiry.timestamp())
        sig = sign_upload_token(
            storage_key=storage_key,
            image_id=image_id,
            expires_at_epoch=exp_epoch,
            secret_key=self._secret,
        )
        root = base_url.rstrip("/")
        url = (
            f"{root}{self._prefix}/scans/{scan_id}/images/{image_id}/content"
            f"?expires={exp_epoch}&sig={sig}"
        )
        return url, expiry

    def put_bytes(self, storage_key: str, data: bytes) -> None:
        path = self._resolve_path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get_bytes(self, storage_key: str) -> bytes | None:
        path = self._resolve_path(storage_key)
        if not path.is_file():
            return None
        return path.read_bytes()

    def exists(self, storage_key: str) -> bool:
        return self._resolve_path(storage_key).is_file()

    def delete_object(self, storage_key: str) -> None:
        path = self._resolve_path(storage_key)
        if path.exists():
            path.unlink()
        # Clean up empty parent directories safely
        parent = path.parent
        while parent != self._root and parent.exists():
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent


def get_storage_backend(settings: Settings) -> StorageBackend:
    if settings.storage_backend == "local":
        return LocalStorageBackend(settings)
    raise ProblemError(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        title="S3 storage adapter not initialized",
        detail="Set STORAGE_BACKEND=local for development or install optional boto3 S3 adapter.",
        code="storage_unavailable",
    )
