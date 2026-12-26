"""Photo processing: re-encode, strip metadata (GPS), cap size, refuse unsafe input."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from app.services.images import MAX_EDGE, MAX_UPLOAD_BYTES, ImageRejected, process_image


def make_image(
    fmt: str, size: tuple[int, int] = (64, 48), mode: str = "RGB", **save: object
) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, (200, 100, 50) if mode == "RGB" else None).save(out, format=fmt, **save)
    return out.getvalue()


def jpeg_with_gps() -> bytes:
    exif = Image.Exif()
    exif[0x8825] = {2: (37.0, 25.0, 0.0), 4: (122.0, 10.0, 0.0)}  # GPSInfo: lat/long
    exif[0x0110] = "Synthetic camera"  # Model
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 20, 30)).save(out, format="JPEG", exif=exif)
    return out.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_accepted_formats_become_jpeg(fmt: str) -> None:
    result = process_image(make_image(fmt))
    assert result.content_type == "image/jpeg"
    with Image.open(io.BytesIO(result.data)) as img:
        assert img.format == "JPEG"
        assert (img.width, img.height) == (64, 48)


def test_metadata_including_gps_is_removed() -> None:
    raw = jpeg_with_gps()
    with Image.open(io.BytesIO(raw)) as before:
        assert before.getexif().get(0x8825)  # the fixture really has GPS
    result = process_image(raw)
    with Image.open(io.BytesIO(result.data)) as after:
        assert not after.getexif()
        assert "exif" not in after.info
        assert b"Synthetic camera" not in result.data


def test_large_photos_are_downscaled() -> None:
    result = process_image(make_image("PNG", size=(4000, 3000)))
    assert max(result.width, result.height) == MAX_EDGE
    assert (result.width, result.height) == (1600, 1200)


def test_transparency_is_flattened() -> None:
    result = process_image(make_image("PNG", mode="RGBA"))
    with Image.open(io.BytesIO(result.data)) as img:
        assert img.mode == "RGB"


def test_orientation_is_applied() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° CW on display
    out = io.BytesIO()
    Image.new("RGB", (80, 40)).save(out, format="JPEG", exif=exif)
    result = process_image(out.getvalue())
    assert (result.width, result.height) == (40, 80)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "empty"),
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
            "usable photo",
        ),
        (b"plain text, not an image", "usable photo"),
        (make_image("JPEG")[:120], "usable photo"),  # truncated
        (make_image("GIF"), "JPEG, PNG or WebP"),
        (make_image("BMP"), "JPEG, PNG or WebP"),
    ],
)
def test_rejected_inputs(raw: bytes, message: str) -> None:
    with pytest.raises(ImageRejected, match=message):
        process_image(raw)


def test_oversized_upload_rejected_before_decoding() -> None:
    with pytest.raises(ImageRejected, match="8 MB"):
        process_image(b"\xff" * (MAX_UPLOAD_BYTES + 1))


def test_decompression_bomb_rejected() -> None:
    # A tiny PNG that declares 10000 x 10000 pixels.
    with pytest.raises(ImageRejected, match="too many pixels"):
        process_image(make_image("PNG", size=(10_000, 10_000), mode="1"))
