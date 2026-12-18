"""Turning untrusted uploaded bytes into a safe file.

The type is decided from the content, never from the name or the declared
type. Images are decoded with an allowlisted decoder, turned upright and
re-encoded as JPEG from bare pixels, which drops EXIF (GPS, camera
serials), XMP, comments and anything hidden after the image data. PDFs
are checked and stored as uploaded. Public photos (car types) are
re-encoded as WebP and scaled down for the web.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from io import BytesIO
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError

from renten.shared.errors import DomainError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000  # 40 megapixels; phone cameras stay below
JPEG_QUALITY = 90
WEBP_QUALITY = 82
PHOTO_MAX_SIDE = 1600  # px; the car page shows photos at most 960 px wide


class RejectedUpload(DomainError):
    pass


@dataclass(frozen=True, slots=True)
class CleanFile:
    content: bytes
    content_type: str
    extension: str


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if data.startswith(b"%PDF-"):
        return "PDF"
    return None


def read_limited(stream: BinaryIO, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read at most ``max_bytes``; the declared size is not trusted."""
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RejectedUpload(f"files are limited to {max_bytes // (1024 * 1024)} MB")
    if not data:
        raise RejectedUpload("the file is empty")
    return data


def sanitise_document(stream: BinaryIO) -> CleanFile:
    data = read_limited(stream)
    kind = _sniff(data)
    if kind is None:
        raise RejectedUpload("only JPEG, PNG, WebP or PDF files are accepted")
    if kind == "PDF":
        if b"%%EOF" not in data[-2048:]:
            raise RejectedUpload("the PDF is incomplete")
        return CleanFile(data, "application/pdf", "pdf")
    return CleanFile(_reencode_image(data, kind), "image/jpeg", "jpg")


def sanitise_photo(stream: BinaryIO, max_side: int = PHOTO_MAX_SIDE) -> CleanFile:
    """A photo for the public site: JPEG, PNG or WebP in, a WebP no wider or
    taller than ``max_side`` out, with no metadata."""
    data = read_limited(stream)
    kind = _sniff(data)
    if kind is None or kind == "PDF":
        raise RejectedUpload("only JPEG, PNG or WebP photos are accepted")
    return CleanFile(
        _reencode_image(data, kind, output="WEBP", max_side=max_side),
        "image/webp",
        "webp",
    )


def _reencode_image(
    data: bytes, kind: str, *, output: str = "JPEG", max_side: int | None = None
) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=[kind]) as probe:
                if probe.width * probe.height > MAX_IMAGE_PIXELS:
                    raise RejectedUpload("the image is too large")
                probe.verify()
            # verify() leaves the image unusable: open it again to decode.
            with Image.open(BytesIO(data), formats=[kind]) as image:
                image.load()
                upright = ImageOps.exif_transpose(image)
                flat = _flatten(upright)
                if max_side is not None:
                    flat.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        # A new image from the bare pixels: no info dict, so no comment,
        # XMP, ICC profile or other metadata can be carried into the output.
        bare = Image.frombytes(flat.mode, flat.size, flat.tobytes())
        out = BytesIO()
        if output == "WEBP":
            bare.save(out, "WEBP", quality=WEBP_QUALITY, method=6)
        else:
            bare.save(out, "JPEG", quality=JPEG_QUALITY)
    except RejectedUpload:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        ValueError,
    ):
        raise RejectedUpload("the image could not be read") from None
    return out.getvalue()


def _flatten(image: Image.Image) -> Image.Image:
    """RGB on a white background (JPEG has no transparency)."""
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")
