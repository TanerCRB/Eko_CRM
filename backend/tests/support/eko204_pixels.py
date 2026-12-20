"""EKO-2-04 K-03/K-04: do two screenshots hold the same pixels? Pure Python, no new dependency.

Two PNGs count as the same image when they decode to the same width, height and RGBA bytes,
whatever their compression, filters or ancillary chunks: different bytes with identical
pixels are identical (K-04, edge "twins"). The reader covers what Chromium's screenshots write
(8-bit greyscale, grey+alpha, RGB or RGBA, not interlaced, no palette).
"""

import hashlib
import struct
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from tests.support import eko203_images as images


@dataclass(frozen=True)
class Rgba:
    width: int
    height: int
    pixels: bytes  # four bytes per pixel, row after row


def unfilter(raw: bytes, width: int, height: int, channels: int) -> list[bytes]:
    stride = width * channels
    rows: list[bytes] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        kind = raw[offset]
        line = bytearray(raw[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        if kind == 2:
            line = bytearray((a + b) & 0xFF for a, b in zip(line, previous, strict=True))
        elif kind in (1, 3, 4):
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                up = previous[i]
                if kind == 1:
                    line[i] = (line[i] + left) & 0xFF
                elif kind == 3:
                    line[i] = (line[i] + (left + up) // 2) & 0xFF
                else:
                    corner = previous[i - channels] if i >= channels else 0
                    line[i] = (line[i] + images.paeth(left, up, corner)) & 0xFF
        elif kind != 0:
            raise ValueError(f"unsupported PNG filter {kind}")
        rows.append(bytes(line))
        previous = line
    return rows


def decode_rgba(png: bytes) -> Rgba:
    parts = images.chunks(png)
    header = next(body for kind, body in parts if kind == b"IHDR")
    width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", header)
    if depth != 8 or colour not in images.CHANNELS or interlace:
        raise ValueError(f"unsupported PNG: depth {depth}, colour {colour}, interlace {interlace}")
    channels = images.CHANNELS[colour]
    raw = zlib.decompress(b"".join(body for kind, body in parts if kind == b"IDAT"))
    out = bytearray()
    for row in unfilter(raw, width, height, channels):
        if channels == 4:
            out += row
        elif channels == 3:
            for x in range(0, len(row), 3):
                out += row[x : x + 3] + b"\xff"
        elif channels == 2:
            for x in range(0, len(row), 2):
                out += bytes((row[x], row[x], row[x], row[x + 1]))
        else:
            for value in row:
                out += bytes((value, value, value, 255))
    return Rgba(width, height, bytes(out))


# F-3 (gate 1, 2026-12-20, C-10 A): two pixels are equal when no channel differs by more than
# this. Captures of one page at 1280 px differ by 1 on about 96 landscape pixels from capture to
# capture; 2 or more is a difference. The one place QA raises it for the tolerance mutation.
TOLERANCE = 1


@dataclass(frozen=True)
class Comparison:
    """Pixels outside the masks: how many differ at all, how many beyond the tolerance, the
    largest channel difference and the first pixel beyond the tolerance."""

    differing: int
    beyond: int
    largest: int
    first_beyond: tuple[int, int] | None


# A rectangle in image pixels: left, top, right, bottom (right and bottom exclusive).
Rect = tuple[int, int, int, int]


def masked(image: Rgba, masks: Sequence[Rect]) -> bytes:
    """The image's pixels with every pixel inside a mask set to transparent black."""
    out = bytearray(image.pixels)
    for left, top, right, bottom in masks:
        if right <= left or bottom <= top:
            raise ValueError(f"an empty mask rectangle {(left, top, right, bottom)}")
        for y in range(max(top, 0), min(bottom, image.height)):
            start = (y * image.width + max(left, 0)) * 4
            end = (y * image.width + min(right, image.width)) * 4
            if end > start:
                out[start:end] = bytes(end - start)
    return bytes(out)


def compare(
    a: Rgba, b: Rgba, masks: Sequence[Rect] = (), tolerance: int | None = None
) -> Comparison:
    """Channel-by-channel comparison of two equal-size images outside `masks`."""
    limit = TOLERANCE if tolerance is None else tolerance
    pa, pb = (masked(a, masks), masked(b, masks)) if masks else (a.pixels, b.pixels)
    differing = beyond = largest = 0
    first_beyond: tuple[int, int] | None = None
    if pa == pb:
        return Comparison(0, 0, 0, None)
    for i in range(0, len(pa), 4):
        if pa[i : i + 4] == pb[i : i + 4]:
            continue
        delta = max(abs(pa[i + k] - pb[i + k]) for k in range(4))
        differing += 1
        largest = max(largest, delta)
        if delta > limit:
            beyond += 1
            if first_beyond is None:
                first_beyond = ((i // 4) % a.width, (i // 4) // a.width)
    return Comparison(differing, beyond, largest, first_beyond)


def pixel_difference(
    first: bytes, second: bytes, masks: Sequence[Rect] = (), tolerance: int | None = None
) -> str | None:
    """None when both PNGs hold the same pixels outside `masks`, within the per-channel
    tolerance (`TOLERANCE` unless given); otherwise what differs. An empty or pixel-less image is
    never "the same" as anything (K-03 edge "nothing")."""
    if first == second and first.startswith(images.PNG_SIGNATURE):
        header = next(body for kind, body in images.chunks(first) if kind == b"IHDR")
        width, height = struct.unpack(">II", header[:8])
        return None if width * height else "an image holds no pixels"
    a, b = decode_rgba(first), decode_rgba(second)
    if a.width * a.height == 0 or b.width * b.height == 0:
        return "an image holds no pixels"
    if (a.width, a.height) != (b.width, b.height):
        return f"dimensions {a.width}x{a.height} vs {b.width}x{b.height}"
    found = compare(a, b, masks, tolerance)
    if found.first_beyond is None:
        return None
    x, y = found.first_beyond
    where = f"first at ({x}, {y}), largest channel difference {found.largest}"
    return f"{found.beyond} pixels differ, {where}"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_directories(
    first: Path,
    second: Path,
    names: list[str],
    masks: Mapping[str, Sequence[Rect]] | None = None,
    tolerance: int | None = None,
) -> dict[str, str | None]:
    """Per expected file name, the pixel difference between the two directories' copies outside
    that name's masks; a file missing on either side is a difference, never a skip."""
    result: dict[str, str | None] = {}
    for name in names:
        a, b = first / name, second / name
        if not a.is_file() or not b.is_file():
            result[name] = f"missing in {first if not a.is_file() else second}"
        else:
            result[name] = pixel_difference(
                a.read_bytes(), b.read_bytes(), (masks or {}).get(name, ()), tolerance
            )
    return result
