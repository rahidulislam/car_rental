from io import BytesIO

import pytest
from PIL import Image

from renten.shared.uploads import (
    MAX_UPLOAD_BYTES,
    RejectedUpload,
    sanitise_document,
    sanitise_photo,
)

GPS_TAG = 0x8825
ORIENTATION_TAG = 0x0112


def jpeg_with_exif(size: tuple[int, int] = (40, 20), orientation: int = 1) -> bytes:
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    exif[0x010F] = "PhoneMaker"  # camera make
    exif[GPS_TAG] = {1: "N", 2: (23.0, 48.0, 0.0), 3: "E", 4: (90.0, 24.0, 0.0)}
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, "JPEG", exif=exif)
    return out.getvalue()


def png(mode: str = "RGBA", size: tuple[int, int] = (10, 10)) -> bytes:
    out = BytesIO()
    Image.new(mode, size).save(out, "PNG")
    return out.getvalue()


def test_jpeg_is_re_encoded_without_exif() -> None:
    original = jpeg_with_exif()
    assert GPS_TAG in Image.open(BytesIO(original)).getexif()

    clean = sanitise_document(BytesIO(original))

    assert (clean.content_type, clean.extension) == ("image/jpeg", "jpg")
    stored = Image.open(BytesIO(clean.content))
    assert dict(stored.getexif()) == {}
    assert b"PhoneMaker" not in clean.content


def test_image_is_turned_upright_before_exif_is_dropped() -> None:
    sideways = jpeg_with_exif(size=(40, 20), orientation=6)  # rotate 90 degrees

    stored = Image.open(BytesIO(sanitise_document(BytesIO(sideways)).content))

    assert stored.size == (20, 40)


@pytest.mark.parametrize("mode", ["RGBA", "LA", "P", "L", "1"])
def test_png_in_any_mode_becomes_a_jpeg(mode: str) -> None:
    clean = sanitise_document(BytesIO(png(mode)))

    assert Image.open(BytesIO(clean.content)).format == "JPEG"


def test_webp_is_accepted() -> None:
    out = BytesIO()
    Image.new("RGB", (8, 8)).save(out, "WEBP")

    assert sanitise_document(BytesIO(out.getvalue())).content_type == "image/jpeg"


def test_pdf_is_kept_as_uploaded() -> None:
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"

    clean = sanitise_document(BytesIO(pdf))

    assert (clean.content, clean.content_type, clean.extension) == (
        pdf,
        "application/pdf",
        "pdf",
    )


@pytest.mark.parametrize(
    "content",
    [
        b"just text, named licence.jpg",
        b"GIF89a....",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        b"",
        b"%PDF-1.4\n1 0 obj<<>>",  # truncated PDF
    ],
    ids=["text", "gif", "svg", "empty", "truncated-pdf"],
)
def test_anything_else_is_refused(content: bytes) -> None:
    with pytest.raises(RejectedUpload):
        sanitise_document(BytesIO(content))


def test_truncated_image_is_refused() -> None:
    whole = jpeg_with_exif(size=(200, 200))

    with pytest.raises(RejectedUpload):
        sanitise_document(BytesIO(whole[: len(whole) // 2]))


def test_size_is_capped_by_reading_not_by_trusting_the_declared_size() -> None:
    oversized = b"\xff\xd8\xff" + b"\0" * MAX_UPLOAD_BYTES

    with pytest.raises(RejectedUpload, match="10 MB"):
        sanitise_document(BytesIO(oversized))


def test_huge_dimensions_are_refused_before_decoding() -> None:
    # 8000 x 6000 one-bit pixels: a small file that would decode to 48 MP.
    with pytest.raises(RejectedUpload, match="too large"):
        sanitise_document(BytesIO(png("1", size=(8000, 6000))))


XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description '
    b'exif:GPSLatitude="23,48N" dc:creator="SECRET-XMP-NAME"/></rdf:RDF></x:xmpmeta>'
)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_xmp_and_comments_do_not_survive(fmt: str) -> None:
    out = BytesIO()
    image = Image.new("RGB", (16, 16), "green")
    if fmt == "JPEG":
        image.save(out, "JPEG", xmp=XMP, comment=b"SECRET-COMMENT")
    else:
        from PIL.PngImagePlugin import PngInfo

        info = PngInfo()
        info.add_itxt("XML:com.adobe.xmp", XMP.decode())
        info.add_text("Comment", "SECRET-COMMENT")
        image.save(out, "PNG", pnginfo=info)
    assert b"SECRET-XMP-NAME" in out.getvalue()

    clean = sanitise_document(BytesIO(out.getvalue())).content

    assert b"SECRET-XMP-NAME" not in clean
    assert b"SECRET-COMMENT" not in clean
    assert b"GPSLatitude" not in clean


# --- public photos (car types) ---------------------------------------------


def test_photo_becomes_a_small_webp_without_exif() -> None:
    clean = sanitise_photo(BytesIO(jpeg_with_exif(size=(4000, 3000))))

    assert (clean.content_type, clean.extension) == ("image/webp", "webp")
    stored = Image.open(BytesIO(clean.content))
    assert stored.format == "WEBP"
    assert stored.size == (1600, 1200)  # scaled down, shape kept
    assert dict(stored.getexif()) == {}
    assert b"PhoneMaker" not in clean.content


def test_small_photo_is_not_enlarged() -> None:
    stored = Image.open(
        BytesIO(sanitise_photo(BytesIO(png("RGB", (300, 200)))).content)
    )
    assert stored.size == (300, 200)


def test_photo_turned_upright() -> None:
    sideways = jpeg_with_exif(size=(40, 20), orientation=6)
    assert Image.open(BytesIO(sanitise_photo(BytesIO(sideways)).content)).size == (
        20,
        40,
    )


def test_a_pdf_is_not_a_photo() -> None:
    with pytest.raises(RejectedUpload, match="photos"):
        sanitise_photo(BytesIO(b"%PDF-1.7\n...\n%%EOF"))
