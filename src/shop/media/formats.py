from enum import StrEnum


class ImageFormat(StrEnum):
    """The values are media types, as in the header `Content-Type`."""

    JPEG = "image/jpeg"
    PNG = "image/png"
    WEBP = "image/webp"


def detect_format(data: bytes) -> ImageFormat | None:
    """Look at the first bytes. Name and type of an upload are claims of the client."""
    if data.startswith(b"\xff\xd8\xff"):
        return ImageFormat.JPEG
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ImageFormat.PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ImageFormat.WEBP
    return None
