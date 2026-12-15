# ============================================================
#  backend/uploads.py — Content-based upload validation
#
#  I decode the uploaded bytes with Pillow instead of trusting
#  the filename extension or the client's Content-Type. A file
#  is accepted only if it really is one of the allowed image
#  formats and its pixel count is sane (blocks decompression
#  bombs before inference ever sees it).
# ============================================================

from __future__ import annotations

from typing import BinaryIO

from PIL import Image, UnidentifiedImageError

# Pillow format name -> extension used when saving
ALLOWED_FORMATS = {
    "PNG": "png",
    "JPEG": "jpg",
    "TIFF": "tiff",
    "BMP": "bmp",
}

# Fundus photos are typically <= ~4000x3000. 50 MP leaves headroom while
# refusing decompression bombs (Pillow's own hard limit is ~179 MP).
MAX_PIXELS = 50_000_000
MIN_SIDE = 32


class UploadRejected(ValueError):
    """Raised with a user-safe message when an upload is not a valid image."""


def validate_image(stream: BinaryIO) -> str:
    """
    Check that `stream` holds a real, allowed image.

    Returns the canonical file extension for the detected format.
    Raises UploadRejected otherwise. The stream is rewound afterwards.
    """
    try:
        stream.seek(0)
        with Image.open(stream) as img:
            fmt = img.format
            width, height = img.size
            if fmt not in ALLOWED_FORMATS:
                raise UploadRejected("Unsupported image format. Use PNG, JPEG, TIFF or BMP.")
            if width * height > MAX_PIXELS:
                raise UploadRejected("Image is too large.")
            if min(width, height) < MIN_SIDE:
                raise UploadRejected("Image is too small to analyse.")
            img.verify()  # structural integrity check (truncated / corrupt files)
    except UploadRejected:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise UploadRejected("File is not a valid image.")
    finally:
        stream.seek(0)
    return ALLOWED_FORMATS[fmt]
