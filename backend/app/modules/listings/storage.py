"""Provider-independent produce photo storage with magic-byte validation and EXIF stripping."""

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def detect_and_validate_image(data: bytes) -> tuple[str, str]:
    """Validate image magic bytes and size; return (mime_type, ext)."""
    if not data:
        raise AppError(
            code="empty_image",
            message="Uploaded image file is empty",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if len(data) > MAX_PHOTO_BYTES:
        raise AppError(
            code="image_too_large",
            message="Image exceeds maximum allowed size of 5 MB",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise AppError(
        code="unsupported_image_format",
        message="Only JPEG, PNG, and WebP images are supported",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


def strip_jpeg_exif(data: bytes) -> bytes:
    """Strip APP1-APP15 metadata (including EXIF/GPS) from JPEG bytes without external deps."""
    if not data.startswith(b"\xff\xd8"):
        return data
    out = bytearray(b"\xff\xd8")
    i = 2
    n = len(data)
    while i < n:
        if data[i] != 0xFF:
            out.extend(data[i:])
            break
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        # SOS (Start of Scan) or EOI: copy rest verbatim
        if marker in (0xDA, 0xD9):
            out.extend((0xFF, marker))
            out.extend(data[i:])
            break
        if marker == 0x00 or (0xD0 <= marker <= 0xD7):
            out.extend((0xFF, marker))
            continue
        if i + 2 > n:
            break
        seg_len = int.from_bytes(data[i : i + 2], "big")
        if seg_len < 2 or i + seg_len > n:
            break
        # Strip APP1 (EXIF/XMP/GPS) and APP2..APP15; keep APP0 (JFIF)
        if 0xE1 <= marker <= 0xEF:
            i += seg_len
            continue
        out.extend((0xFF, marker))
        out.extend(data[i : i + seg_len])
        i += seg_len
    return bytes(out)


def sanitize_image_bytes(data: bytes) -> tuple[bytes, str, str]:
    """Validate image bytes and strip EXIF/GPS metadata for JPEG files."""
    mime, ext = detect_and_validate_image(data)
    cleaned = strip_jpeg_exif(data) if mime == "image/jpeg" else data
    return cleaned, mime, ext


@dataclass
class StoredPhoto:
    object_key: str
    url: str
    content_type: str
    size_bytes: int


class PhotoStorageProvider(Protocol):
    async def save_photo(
        self, *, farmer_id: uuid.UUID, data: bytes, api_v1_prefix: str
    ) -> StoredPhoto:
        ...

    async def delete_photo(self, *, object_key: str) -> bool:
        ...

    async def read_photo(self, *, object_key: str) -> tuple[bytes, str] | None:
        ...


class LocalDiskPhotoStorage:
    """Development local filesystem storage adapter."""

    def __init__(self, base_dir: str) -> None:
        self._root = Path(base_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, object_key: str) -> Path:
        target = (self._root / object_key).resolve()
        if not str(target).startswith(str(self._root)):
            raise AppError(
                code="invalid_object_key",
                message="Invalid photo path",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return target

    async def save_photo(
        self, *, farmer_id: uuid.UUID, data: bytes, api_v1_prefix: str
    ) -> StoredPhoto:
        cleaned, mime, ext = sanitize_image_bytes(data)
        filename = f"{uuid.uuid4().hex}.{ext}"
        object_key = f"{farmer_id}/{filename}"
        path = self._safe_path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(cleaned)
        return StoredPhoto(
            object_key=object_key,
            url=f"{api_v1_prefix}/listings/photos/{object_key}",
            content_type=mime,
            size_bytes=len(cleaned),
        )

    async def delete_photo(self, *, object_key: str) -> bool:
        path = self._safe_path(object_key)
        if path.exists():
            path.unlink()
            return True
        return False

    async def read_photo(self, *, object_key: str) -> tuple[bytes, str] | None:
        path = self._safe_path(object_key)
        if not path.exists():
            return None
        ext = path.suffix.lower().lstrip(".")
        mime = {v: k for k, v in ALLOWED_MIME_EXTENSIONS.items()}.get(
            ext, "application/octet-stream"
        )
        return path.read_bytes(), mime


class R2PhotoStorage:
    """Cloudflare R2 / S3-compatible object storage via AWS SigV4 HTTP requests."""

    def __init__(self, settings: Settings) -> None:
        if (
            not settings.r2_endpoint_url
            or not settings.r2_access_key_id
            or not settings.r2_secret_access_key
            or not settings.r2_bucket_name
        ):
            raise AppError(
                code="storage_not_configured",
                message="Cloudflare R2 storage credentials are not configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        self._endpoint = settings.r2_endpoint_url.rstrip("/")
        self._access_key = settings.r2_access_key_id
        self._secret_key = settings.r2_secret_access_key
        self._bucket = settings.r2_bucket_name

    def _sign_headers(
        self, *, method: str, object_key: str, payload: bytes, content_type: str
    ) -> tuple[str, dict[str, str]]:
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        region = "auto"
        service = "s3"
        host = self._endpoint.replace("https://", "").replace("http://", "").split("/")[0]
        canonical_uri = f"/{self._bucket}/{object_key}"
        payload_hash = hashlib.sha256(payload).hexdigest()
        canonical_headers = (
            f"host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = (
            f"{method}\n{canonical_uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )
        scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n"
            f"{hashlib.sha256(canonical_request.encode()).hexdigest()}"
        )

        def _sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        k_date = _sign(("AWS4" + self._secret_key).encode("utf-8"), date_stamp)
        k_region = _sign(k_date, region)
        k_service = _sign(k_region, service)
        k_signing = _sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        auth = (
            f"AWS4-HMAC-SHA256 Credential={self._access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        headers = {
            "Host": host,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": auth,
            "Content-Type": content_type,
        }
        return f"{self._endpoint}{canonical_uri}", headers

    async def save_photo(
        self, *, farmer_id: uuid.UUID, data: bytes, api_v1_prefix: str
    ) -> StoredPhoto:
        cleaned, mime, ext = sanitize_image_bytes(data)
        object_key = f"{farmer_id}/{uuid.uuid4().hex}.{ext}"
        url, headers = self._sign_headers(
            method="PUT", object_key=object_key, payload=cleaned, content_type=mime
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.put(url, content=cleaned, headers=headers)
        if resp.status_code >= 400:
            raise AppError(
                code="photo_upload_failed",
                message=f"Object storage upload failed ({resp.status_code})",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return StoredPhoto(
            object_key=object_key,
            url=f"{api_v1_prefix}/listings/photos/{object_key}",
            content_type=mime,
            size_bytes=len(cleaned),
        )

    async def delete_photo(self, *, object_key: str) -> bool:
        url, headers = self._sign_headers(
            method="DELETE",
            object_key=object_key,
            payload=b"",
            content_type="application/octet-stream",
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(url, headers=headers)
        return resp.status_code < 400

    async def read_photo(self, *, object_key: str) -> tuple[bytes, str] | None:
        url, headers = self._sign_headers(
            method="GET",
            object_key=object_key,
            payload=b"",
            content_type="application/octet-stream",
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            return None
        return resp.content, resp.headers.get("content-type", "image/jpeg")


def get_photo_storage(settings: Settings) -> PhotoStorageProvider:
    if settings.storage_backend == "r2":
        return R2PhotoStorage(settings)
    return LocalDiskPhotoStorage(settings.local_media_dir)

