"""EKO-2-03 K-06 (repository half): no committed evidence image shows a QR code.

Every image under `docs/evidence/EKO-2-03/` is a PNG and holds no QR finder-pattern triple
(`tests.support.eko203_images`); without its finder patterns a QR code cannot be decoded. The
detector is shown to find a planted QR-like pattern set and to pass a plain image; the live
contrast (the same enrolment capture without its mask) is in
`tests/runtime/test_eko203_sign_in_look.py`.
"""

from pathlib import Path

import pytest

from tests.support import eko203_images as images
from tests.support.repo import REPO_ROOT

EVIDENCE = REPO_ROOT / "docs" / "evidence" / "EKO-2-03"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
MODULE = 4


def evidence_images() -> list[Path]:
    return sorted(p for p in EVIDENCE.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES)


def finder_grid(size: int = 25, corners: int = 3) -> list[bytes]:
    """A QR-sized module grid with finder patterns at `corners` of its corners, as pixels."""
    modules = [[0] * size for _ in range(size)]
    origins = [(0, 0), (size - 7, 0), (0, size - 7)][:corners]
    for ox, oy in origins:
        for y in range(7):
            for x in range(7):
                ring = max(abs(x - 3), abs(y - 3))
                modules[oy + y][ox + x] = 1 if ring in (0, 1, 3) else 0
    quiet = 4
    pixels: list[bytes] = []
    width = (size + 2 * quiet) * MODULE
    for row in [[0] * size] * quiet + modules + [[0] * size] * quiet:
        line = bytes(
            0 if value else 255 for value in [0] * quiet + row + [0] * quiet for _ in range(MODULE)
        )
        assert len(line) == width
        pixels.extend([line] * MODULE)
    return pixels


def test_k06_the_detector_finds_a_planted_finder_triple() -> None:
    assert len(images.qr_finder_triples(images.encode_grey_png(finder_grid()))) == 1


def test_k06_the_detector_passes_two_finders_and_a_plain_image() -> None:
    assert images.qr_finder_triples(images.encode_grey_png(finder_grid(corners=2))) == []
    plain = [bytes([255] * 64)] * 64
    assert images.qr_finder_triples(images.encode_grey_png(plain)) == []


def test_k06_evidence_holds_images_and_each_is_a_png() -> None:
    found = evidence_images()
    assert found, "no evidence image committed (K-07)"
    assert [p.name for p in found if not p.read_bytes().startswith(images.PNG_SIGNATURE)] == []


@pytest.mark.parametrize("name", [p.name for p in evidence_images()] or ["<none>"])
def test_k06_no_committed_evidence_image_shows_a_qr_code(name: str) -> None:
    path = EVIDENCE / name
    assert path.is_file(), "no evidence image to check"
    assert images.qr_finder_triples(path.read_bytes()) == []


# EKO-2-04 K-04 (gate 1, 2026-12-19, C-3 A): a light-scheme screenshot of the rebuilt image that
# differs from the EKO-2-03 one is committed under EKO-2-04's own evidence; the same guard scans
# that directory too. Every assertion above on `docs/evidence/EKO-2-03/` stays as it is.
EVIDENCE_EKO204 = REPO_ROOT / "docs" / "evidence" / "EKO-2-04"


def eko204_evidence_images() -> list[Path]:
    if not EVIDENCE_EKO204.is_dir():
        return []
    return sorted(p for p in EVIDENCE_EKO204.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES)


def test_k06_eko204_evidence_images_are_pngs() -> None:
    found = eko204_evidence_images()
    assert [p.name for p in found if not p.read_bytes().startswith(images.PNG_SIGNATURE)] == []


@pytest.mark.parametrize("name", [p.name for p in eko204_evidence_images()] or ["<none>"])
def test_k06_no_committed_eko204_evidence_image_shows_a_qr_code(name: str) -> None:
    if name == "<none>":
        assert eko204_evidence_images() == [], "an EKO-2-04 evidence image was not scanned"
        return
    path = EVIDENCE_EKO204 / name
    assert path.is_file(), "no evidence image to check"
    assert images.qr_finder_triples(path.read_bytes()) == []
