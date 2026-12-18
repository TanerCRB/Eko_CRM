"""Render the login theme's PNG images from the read-only P2 sources (EKO-2-03, Q-A7 A).

ADR-0003 lets the login theme ship PNG but not SVG, so the P2 artwork, the leaf mark and the
three field/button icons are rasterised at device scale 2 by the backend project's pinned,
repository-authenticated Chromium (`tests/support/chromium.py`). The SVG sources stay only in
`docs/prototype/P2/` and are only read here. Each PNG keeps only its critical chunks (IHDR,
IDAT, IEND) plus transparency, so no ancillary text chunk reaches the theme (ADR-0003-C29
scans PNG bytes).

Run from the repository root:

    uv run --project backend python scripts/render-login-images.py

It prints, for the review record, the SHA-256 of every output and of every source as Git
stores it (LF line ends).
"""

from __future__ import annotations

import hashlib
import re
import struct
import sys
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
P2 = REPO_ROOT / "docs" / "prototype" / "P2"
OUTPUT = REPO_ROOT / "identity" / "themes" / "eko-crm" / "login" / "resources" / "img"
SCALE = 2
MUTED = "#64716a"  # P2 --color-muted: the field icons
PAPER = "#ffffff"  # P2 --color-paper: the arrow on the dark-green button
KEPT_CHUNKS = frozenset({b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"})
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Image:
    output: str
    source: Path
    width: int
    height: int
    svg: str


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sized_svg(svg: str, width: int, height: int) -> str:
    """The SVG with an explicit CSS-pixel size (its viewBox unchanged)."""
    return svg.replace("<svg ", f'<svg width="{width}" height="{height}" ', 1)


def icon_svg(paths_source: str, name: str, colour: str) -> str:
    """One icon exactly as P2's `components.js` `icon()` draws it, in a fixed colour."""
    found = re.search(rf"^\s*{name}: '([^']*)',?\s*$", paths_source, re.MULTILINE)
    if found is None:
        raise SystemExit(f"icon {name!r} not found in components.js")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{colour}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f"{found.group(1)}</svg>"
    )


def images() -> list[Image]:
    landscape = P2 / "assets" / "login-fields.svg"
    mark = P2 / "assets" / "mark.svg"
    components = P2 / "src" / "components.js"
    paths = read_text(components)
    return [
        Image("landscape.png", landscape, 550, 365, read_text(landscape)),
        Image("mark.png", mark, 48, 48, read_text(mark)),
        Image("icon-mail.png", components, 24, 24, icon_svg(paths, "mail", MUTED)),
        Image("icon-lock.png", components, 24, 24, icon_svg(paths, "lock", MUTED)),
        Image("icon-arrow.png", components, 24, 24, icon_svg(paths, "arrow", PAPER)),
    ]


def strip_ancillary(png: bytes) -> bytes:
    """The PNG with every chunk dropped except the critical ones and transparency."""
    if not png.startswith(PNG_SIGNATURE):
        raise SystemExit("the renderer did not return a PNG")
    out = [PNG_SIGNATURE]
    index = len(PNG_SIGNATURE)
    while index < len(png):
        (length,) = struct.unpack(">I", png[index : index + 4])
        kind = png[index + 4 : index + 8]
        end = index + 12 + length
        body = png[index + 8 : index + 8 + length]
        (crc,) = struct.unpack(">I", png[end - 4 : end])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            raise SystemExit(f"chunk {kind!r} fails its CRC")
        if kind in KEPT_CHUNKS:
            out.append(png[index:end])
        index = end
    return b"".join(out)


def stored(path: Path) -> bytes:
    """A text source as Git stores it (LF), so its hash does not depend on the checkout."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render(chromium: Path, items: list[Image]) -> dict[str, bytes]:
    from playwright.sync_api import sync_playwright

    rendered: dict[str, bytes] = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(chromium), headless=True)
        try:
            for item in items:
                context = browser.new_context(
                    viewport={"width": item.width, "height": item.height},
                    device_scale_factor=SCALE,
                )
                page = context.new_page()
                page.set_content(
                    "<!DOCTYPE html><html><head><style>html,body{margin:0;padding:0;"
                    "background:transparent}svg{display:block}</style></head><body>"
                    f"{sized_svg(item.svg, item.width, item.height)}</body></html>"
                )
                shot = page.locator("svg").screenshot(omit_background=True, type="png")
                rendered[item.output] = strip_ancillary(shot)
                context.close()
        finally:
            browser.close()
    return rendered


def main() -> int:
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    from tests.support.chromium import install_chromium

    items = images()
    with tempfile.TemporaryDirectory(prefix="eko203-chromium-") as directory:
        chromium = install_chromium(Path(directory))
        rendered = render(chromium, items)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for item in items:
        data = rendered[item.output]
        (OUTPUT / item.output).write_bytes(data)
        source = item.source.relative_to(REPO_ROOT).as_posix()
        sys.stdout.write(
            f"{item.output}\t{len(data)} bytes\tsha256 {sha256(data)}\t"
            f"from {source} sha256 {sha256(stored(item.source))}\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
