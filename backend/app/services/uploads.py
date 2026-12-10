"""Accept a single image or a zip of images from an upload."""

import io
import zipfile
from pathlib import PurePosixPath

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings
from app.services.images import InvalidImage, ProcessedImage, process_image

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
_CHUNK = 1024 * 1024


def read_limited(file: UploadFile, limit_bytes: int) -> bytes:
    """Read an upload without ever holding more than limit_bytes + 1 in memory."""
    data = file.file.read(limit_bytes + 1)
    if len(data) > limit_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds the {limit_bytes // (1024 * 1024)}MB limit")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file is empty")
    return data


def is_zip(raw: bytes) -> bool:
    return raw[:4] == b"PK\x03\x04" and zipfile.is_zipfile(io.BytesIO(raw))


def process_single(raw: bytes, filename: str) -> ProcessedImage:
    try:
        return process_image(raw)
    except InvalidImage as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"'{filename}': {exc}") from None


def process_zip(raw: bytes) -> tuple[list[ProcessedImage], list[str]]:
    settings = get_settings()
    per_entry_limit = settings.max_upload_mb * 1024 * 1024
    total_limit = settings.max_zip_uncompressed_mb * 1024 * 1024

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Uploaded file is not a valid zip archive") from None

    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > settings.max_zip_entries:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Zip has more than {settings.max_zip_entries} files")

    processed: list[ProcessedImage] = []
    skipped: list[str] = []
    total_read = 0

    for info in infos:
        # Only the final path component is ever used, so "../../x.jpg" cannot
        # escape anything (nothing is written to disk anyway).
        name = PurePosixPath(info.filename.replace("\\", "/")).name
        ext = PurePosixPath(name).suffix.lower()
        junk = info.filename.startswith("__MACOSX/") or name.startswith(".")
        if not name or junk or ext not in ALLOWED_EXTENSIONS:
            skipped.append(info.filename)
            continue
        if info.file_size > per_entry_limit or total_read + info.file_size > total_limit:
            skipped.append(info.filename)
            continue

        # The declared size can lie, so enforce the limit on the bytes actually read.
        with zf.open(info) as fh:
            data = fh.read(per_entry_limit + 1)
        if len(data) > per_entry_limit:
            skipped.append(info.filename)
            continue
        total_read += len(data)
        if total_read > total_limit:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Zip expands to more data than allowed")

        try:
            processed.append(process_image(data))
        except InvalidImage:
            skipped.append(info.filename)

    return processed, skipped
