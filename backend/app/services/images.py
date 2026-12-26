"""Photo processing for food finds (D37).

Every upload is decoded and re-encoded server-side, never stored as sent:
- only JPEG, PNG and WebP are accepted (no SVG or other formats that can carry script);
- decompression bombs are refused;
- EXIF orientation is applied, then **all metadata is dropped**: phone photos carry GPS
  coordinates, and re-encoding removes them;
- the longest edge is capped at 1600 px and the result is saved as a progressive JPEG.
"""

from __future__ import annotations

import hashlib
import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_STORED_BYTES = 3 * 1024 * 1024
MAX_SOURCE_PIXELS = 40_000_000
MAX_EDGE = 1600
RECEIPT_MAX_EDGE = 2400  # long receipts need more pixels to stay legible
JPEG_QUALITY = 82
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


class ImageRejected(ValueError):
    """Message is safe to show to users."""


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes
    width: int
    height: int
    sha256: str
    content_type: str = "image/jpeg"


def process_image(raw: bytes, *, max_edge: int = MAX_EDGE) -> ProcessedImage:
    """Re-encode as JPEG without metadata, longest edge at most ``max_edge``."""
    if not raw:
        raise ImageRejected("The photo is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ImageRejected("The photo is too large (8 MB max).")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(raw)) as probe:
                if probe.format not in ALLOWED_FORMATS:
                    raise ImageRejected("Use a JPEG, PNG or WebP photo.")
                if probe.width * probe.height > MAX_SOURCE_PIXELS:
                    raise ImageRejected("The photo has too many pixels.")
                probe.verify()  # structural check; the image must be reopened after
            with Image.open(io.BytesIO(raw)) as source:
                source.load()
                image = ImageOps.exif_transpose(source)
        except ImageRejected:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ImageRejected("The photo has too many pixels.") from exc
        except UnidentifiedImageError as exc:
            raise ImageRejected("That file isn't a usable photo.") from exc
        except (OSError, SyntaxError, ValueError) as exc:  # truncated or corrupt data
            raise ImageRejected("That file isn't a usable photo.") from exc

    image.thumbnail((max_edge, max_edge))
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        flattened = Image.new("RGB", rgba.size, (255, 255, 255))
        flattened.paste(rgba, mask=rgba.getchannel("A"))
        image = flattened
    elif image.mode != "RGB":
        image = image.convert("RGB")

    out = io.BytesIO()
    # No exif/icc arguments: Pillow writes none, so all source metadata is gone.
    image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    data = out.getvalue()
    if len(data) > MAX_STORED_BYTES:  # rare even at 2400 px / q82; defensive
        raise ImageRejected("The photo is too large after processing.")
    return ProcessedImage(
        data=data, width=image.width, height=image.height, sha256=hashlib.sha256(data).hexdigest()
    )
