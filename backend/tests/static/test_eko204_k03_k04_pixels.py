"""EKO-2-04 K-03/K-04 (pure half): the pixel comparison the runtime captures are judged by.

Two PNGs are the same image when they decode to the same size and RGBA pixels: different bytes
with identical pixels are identical (K-04 edge "twins"); one differing pixel, a different size,
an empty image or a missing file is a difference, never a pass (K-03 edge "nothing").
"""

import struct
import zlib
from pathlib import Path

import pytest

from tests.support import eko203_images as images
from tests.support import eko204_pixels as px
from tests.support.repo import REPO_ROOT

EKO203 = REPO_ROOT / "docs" / "evidence" / "EKO-2-03"


def chunk(kind: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def png(
    rows: list[bytes], colour: int = 6, filter_kind: int = 0, level: int = 6, extra: bytes = b""
) -> bytes:
    width = len(rows[0]) // images.CHANNELS[colour] if rows else 0
    channels = images.CHANNELS[colour]
    data = bytearray()
    previous = bytes(len(rows[0])) if rows else b""
    for row in rows:
        if filter_kind == 1:
            line = bytes(
                (row[i] - (row[i - channels] if i >= channels else 0)) & 0xFF
                for i in range(len(row))
            )
        elif filter_kind == 2:
            line = bytes((row[i] - previous[i]) & 0xFF for i in range(len(row)))
        else:
            line = row
        data += bytes([filter_kind]) + line
        previous = row
    return (
        images.PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(rows), 8, colour, 0, 0, 0))
        + extra
        + chunk(b"IDAT", zlib.compress(bytes(data), level))
        + chunk(b"IEND", b"")
    )


IMAGE = [bytes(b for x in range(4) for b in (10 * y, 20 * x, 30, 255)) for y in range(3)]


def test_identical_pixels_in_different_bytes_are_the_same_image() -> None:
    plain = png(IMAGE)
    variants = [
        png(IMAGE, filter_kind=1),
        png(IMAGE, filter_kind=2),
        png(IMAGE, level=0),
        png(IMAGE, extra=chunk(b"tEXt", b"Software\x00fixture")),
        png([bytes(b for i, b in enumerate(row) if i % 4 != 3) for row in IMAGE], colour=2),
    ]
    for variant in variants:
        assert variant != plain
        assert px.pixel_difference(plain, variant) is None


def test_one_differing_pixel_is_named_with_its_position() -> None:
    changed = [bytearray(row) for row in IMAGE]
    changed[2][4 * 3 + 1] ^= 0x10
    found = px.pixel_difference(png(IMAGE), png([bytes(row) for row in changed]))
    assert found == "1 pixels differ, first at (3, 2), largest channel difference 16"


def test_a_different_size_is_named() -> None:
    assert px.pixel_difference(png(IMAGE), png(IMAGE[:2])) == "dimensions 4x3 vs 4x2"


def test_an_image_without_pixels_is_never_the_same() -> None:
    empty = (
        images.PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 0, 0, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b""))
        + chunk(b"IEND", b"")
    )
    assert px.pixel_difference(empty, empty) == "an image holds no pixels"


def test_a_missing_file_is_a_difference(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "x.png").write_bytes(png(IMAGE))
    found = px.compare_directories(tmp_path / "a", tmp_path / "b", ["x.png"])
    assert found["x.png"] is not None and found["x.png"].startswith("missing in ")


@pytest.mark.parametrize("name", ["login-390.png", "mfa-code-390.png"])
def test_a_real_screenshot_decodes_and_equals_itself_re_encoded(name: str) -> None:
    """Premise on a committed Chromium screenshot: the decoder reads it, and the same pixels
    re-encoded with another filter and compression compare equal, one changed pixel not."""
    data = (EKO203 / name).read_bytes()
    image = px.decode_rgba(data)
    assert image.width == 390 and image.height >= 844
    stride = image.width * 4
    rows = [image.pixels[y * stride : (y + 1) * stride] for y in range(image.height)]
    assert px.pixel_difference(data, png(rows, filter_kind=2, level=1)) is None
    rows[0] = bytes([rows[0][0] ^ 0xFF]) + rows[0][1:]
    found = px.pixel_difference(data, png(rows))
    assert found is not None and found.startswith("1 pixels differ, first at (0, 0)")


def test_a_difference_inside_a_mask_is_ignored_and_one_outside_is_named() -> None:
    changed = [bytearray(row) for row in IMAGE]
    changed[1][4 * 2] ^= 0x10  # pixel (2, 1)
    other = png([bytes(row) for row in changed])
    assert px.pixel_difference(png(IMAGE), other, [(2, 1, 3, 2)]) is None
    assert px.pixel_difference(png(IMAGE), other, [(0, 0, 2, 3)]) == (
        "1 pixels differ, first at (2, 1), largest channel difference 16"
    )
    changed[0][0] ^= 0x10
    both = png([bytes(row) for row in changed])
    assert px.pixel_difference(png(IMAGE), both, [(2, 1, 3, 2)]) == (
        "1 pixels differ, first at (0, 0), largest channel difference 16"
    )


def test_an_empty_mask_rectangle_is_refused() -> None:
    with pytest.raises(ValueError, match="empty mask"):
        px.pixel_difference(png(IMAGE), png(IMAGE[:2] + [IMAGE[0]]), [(2, 1, 2, 2)])


def test_directory_masks_apply_per_name(tmp_path: Path) -> None:
    changed = [bytearray(row) for row in IMAGE]
    changed[1][4 * 2] ^= 0x10
    for side, rows in (("a", IMAGE), ("b", [bytes(row) for row in changed])):
        (tmp_path / side).mkdir()
        for name in ("x.png", "y.png"):
            (tmp_path / side / name).write_bytes(png(rows))
    found = px.compare_directories(
        tmp_path / "a", tmp_path / "b", ["x.png", "y.png"], {"x.png": [(2, 1, 3, 2)]}
    )
    assert found == {
        "x.png": None,
        "y.png": "1 pixels differ, first at (2, 1), largest channel difference 16",
    }


# F-3 (C-10 A): a per-channel tolerance of exactly `px.TOLERANCE` ----------------------------


def shifted(delta: int, pixels: list[tuple[int, int]]) -> bytes:
    changed = [bytearray(row) for row in IMAGE]
    for x, y in pixels:
        changed[y][4 * x + 1] = (changed[y][4 * x + 1] + delta) & 0xFF
    return png([bytes(row) for row in changed])


def test_the_tolerance_is_one() -> None:
    assert px.TOLERANCE == 1


def test_a_channel_difference_of_one_is_tolerated_and_counted() -> None:
    other = shifted(1, [(0, 0), (3, 2)])
    assert px.pixel_difference(png(IMAGE), other) is None
    found = px.compare(px.decode_rgba(png(IMAGE)), px.decode_rgba(other))
    assert found == px.Comparison(differing=2, beyond=0, largest=1, first_beyond=None)


def test_a_channel_difference_of_two_is_a_difference() -> None:
    other = shifted(2, [(1, 1)])
    assert px.pixel_difference(png(IMAGE), other) == (
        "1 pixels differ, first at (1, 1), largest channel difference 2"
    )


def test_only_pixels_beyond_the_tolerance_are_counted_as_differing() -> None:
    changed = [bytearray(row) for row in IMAGE]
    changed[0][1] += 1  # (0, 0) by 1
    changed[2][4 * 3 + 2] += 2  # (3, 2) by 2
    other = png([bytes(row) for row in changed])
    found = px.compare(px.decode_rgba(png(IMAGE)), px.decode_rgba(other))
    assert found == px.Comparison(differing=2, beyond=1, largest=2, first_beyond=(3, 2))


def test_a_raised_tolerance_hides_a_large_difference() -> None:
    """The K-03/K-04 tolerance mutation's premise: at 200 a delta of about 200 passes."""
    other = shifted(200, [(2, 0)])
    assert px.pixel_difference(png(IMAGE), other) is not None
    assert px.pixel_difference(png(IMAGE), other, tolerance=200) is None
