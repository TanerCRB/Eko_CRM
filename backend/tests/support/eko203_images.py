"""EKO-2-03 K-06: does a screenshot show a QR code? Pure Python, no new dependency.

A QR code cannot be decoded without its three finder patterns: square rings whose dark/light
runs read 1:1:3:1:1 through their centre, both across and down, at the corners of a right
isosceles triangle with equal module sizes. `qr_finder_triples` finds such triples in a PNG;
an image with none holds no decodable QR code. The PNG reader covers what Chromium's
screenshots write (8-bit greyscale, RGB or RGBA, any filter, not interlaced).
"""

import math
import struct
import zlib
from dataclasses import dataclass

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


@dataclass(frozen=True)
class Grey:
    width: int
    height: int
    rows: list[bytes]  # one byte per pixel, 0 dark .. 255 light


def chunks(png: bytes) -> list[tuple[bytes, bytes]]:
    if not png.startswith(PNG_SIGNATURE):
        raise ValueError("not a PNG image")
    found: list[tuple[bytes, bytes]] = []
    index = len(PNG_SIGNATURE)
    while index < len(png):
        (length,) = struct.unpack(">I", png[index : index + 4])
        found.append((png[index + 4 : index + 8], png[index + 8 : index + 8 + length]))
        index += 12 + length
    return found


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_png(png: bytes) -> Grey:
    """The image as one grey byte per pixel (luma of RGB; alpha composited on white)."""
    parts = chunks(png)
    header = next(body for kind, body in parts if kind == b"IHDR")
    width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", header)
    if depth != 8 or colour not in CHANNELS or interlace:
        raise ValueError(f"unsupported PNG: depth {depth}, colour {colour}, interlace {interlace}")
    channels = CHANNELS[colour]
    raw = zlib.decompress(b"".join(body for kind, body in parts if kind == b"IDAT"))
    stride = width * channels
    rows: list[bytes] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        kind = raw[offset]
        line = bytearray(raw[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            up = previous[i]
            corner = previous[i - channels] if i >= channels else 0
            if kind == 1:
                line[i] = (line[i] + left) & 0xFF
            elif kind == 2:
                line[i] = (line[i] + up) & 0xFF
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 0xFF
            elif kind == 4:
                line[i] = (line[i] + paeth(left, up, corner)) & 0xFF
        previous = line
        grey = bytearray(width)
        for x in range(width):
            pixel = line[x * channels : (x + 1) * channels]
            if channels >= 3:
                value = (299 * pixel[0] + 587 * pixel[1] + 114 * pixel[2]) // 1000
            else:
                value = pixel[0]
            if channels in (2, 4):
                alpha = pixel[-1]
                value = (value * alpha + 255 * (255 - alpha)) // 255
            grey[x] = value
        rows.append(bytes(grey))
    return Grey(width, height, rows)


def runs(values: bytes) -> list[tuple[bool, int, int]]:
    """(dark, start, length) runs of a line, dark meaning below mid-grey."""
    found: list[tuple[bool, int, int]] = []
    start = 0
    for index in range(1, len(values) + 1):
        if index == len(values) or (values[index] < 128) != (values[start] < 128):
            found.append((values[start] < 128, start, index - start))
            start = index
    return found


def ratio_centres(values: bytes) -> list[tuple[float, float]]:
    """(centre, module size) of every dark-light-dark-light-dark 1:1:3:1:1 run in a line."""
    found: list[tuple[float, float]] = []
    line = runs(values)
    for i in range(len(line) - 4):
        window = line[i : i + 5]
        if not window[0][0]:
            continue
        lengths = [length for _, _, length in window]
        module = sum(lengths) / 7
        if module < 1.5:
            continue
        expected = (1, 1, 3, 1, 1)
        if all(
            abs(length - want * module) <= max(1.0, 0.5 * module)
            for length, want in zip(lengths, expected, strict=True)
        ):
            centre_run = window[2]
            found.append((centre_run[1] + centre_run[2] / 2, module))
    return found


@dataclass(frozen=True)
class Finder:
    x: float
    y: float
    module: float


def finders(image: Grey) -> list[Finder]:
    """Centres where a horizontal 1:1:3:1:1 run is confirmed by a vertical one."""
    columns: dict[int, bytes] = {}

    def column(x: int) -> bytes:
        if x not in columns:
            columns[x] = bytes(row[x] for row in image.rows)
        return columns[x]

    found: list[Finder] = []
    for y in range(image.height):
        for cx, module in ratio_centres(image.rows[y]):
            x = int(cx)
            for cy, vertical in ratio_centres(column(x)):
                if abs(cy - y) <= module and abs(vertical - module) <= 0.4 * module:
                    found.append(Finder(cx, cy, (module + vertical) / 2))
    merged: list[Finder] = []
    for item in found:
        if not any(math.dist((item.x, item.y), (m.x, m.y)) < 3 * m.module for m in merged):
            merged.append(item)
    return merged


def qr_finder_triples(png: bytes) -> list[tuple[Finder, Finder, Finder]]:
    """Every triple of finder centres placed as a QR code places them."""
    candidates = finders(decode_png(png))
    triples: list[tuple[Finder, Finder, Finder]] = []
    for i, a in enumerate(candidates):
        for j in range(i + 1, len(candidates)):
            for k in range(j + 1, len(candidates)):
                b, c = candidates[j], candidates[k]
                modules = (a.module, b.module, c.module)
                if max(modules) > 1.4 * min(modules):
                    continue
                sides = sorted(
                    (math.dist((p.x, p.y), (q.x, q.y)) for p, q in ((a, b), (b, c), (a, c)))
                )
                short, middle, long = sides
                if short < 7 * min(modules):
                    continue
                if middle <= 1.15 * short and abs(long - short * math.sqrt(2)) <= 0.15 * long:
                    triples.append((a, b, c))
    return triples


def encode_grey_png(rows: list[bytes]) -> bytes:
    """A greyscale PNG of the given rows (for fixtures)."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    width, height = len(rows[0]), len(rows)
    data = b"".join(b"\x00" + row for row in rows)
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(data))
        + chunk(b"IEND", b"")
    )
