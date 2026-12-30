import pytest

from shop.media.formats import ImageFormat, detect_format


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\xff\xd8\xff\xe0", ImageFormat.JPEG),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", ImageFormat.WEBP),
        (b"RIFF\x24\x00\x00\x00WAVEfmt ", None),
    ],
)
def test_formats_are_recognized(data: bytes, expected: ImageFormat | None) -> None:
    assert detect_format(data) == expected
