"""Turn untrusted uploaded bytes into clean, bounded JPEGs.

Everything here works on bytes in memory: nothing user-supplied is ever
written to disk or trusted by filename/extension, and nothing is decoded
before its declared dimensions have been checked.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

FULL_MAX_DIM = 1600
THUMB_MAX_DIM = 480


class InvalidImage(Exception):
    pass


@dataclass
class ProcessedImage:
    full: bytes
    thumb: bytes


def _to_rgb(img: Image.Image) -> Image.Image:
    # Flatten transparency onto white; a plain convert("RGB") turns the
    # transparent background of PNG cut-outs black, which wrecks color detection.
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    return img.convert("RGB")


def _encode(img: Image.Image, max_dim: int, quality: int) -> bytes:
    out = img.copy()
    out.thumbnail((max_dim, max_dim))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def process_image(raw: bytes) -> ProcessedImage:
    max_pixels = get_settings().max_image_pixels
    try:
        probe = Image.open(io.BytesIO(raw))
        width, height = probe.size  # header only, no pixel decode yet
        if width * height > max_pixels:
            raise InvalidImage("image dimensions are too large")
        probe.verify()
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)  # honor the camera's rotation flag
        img = _to_rgb(img)
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise InvalidImage("not a valid image") from None
    return ProcessedImage(full=_encode(img, FULL_MAX_DIM, 88), thumb=_encode(img, THUMB_MAX_DIM, 80))
