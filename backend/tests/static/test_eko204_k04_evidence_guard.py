"""EKO-2-04 K-04: the K-06 QR guard of EKO-2-03 also scans `docs/evidence/EKO-2-04/`.

A light-scheme screenshot of the rebuilt image that differs from the base capture outside the
F-2 mask is committed under EKO-2-04's evidence (C-3 A), so the guard must find the images there
and no QR finder-pattern triple in any of them. The planted contrast runs whether or not a real
image is committed: a QR-bearing PNG placed in the EKO-2-04 directory is named by the guard.
"""

from pathlib import Path

import pytest

from tests.static import test_eko203_k06_evidence_images as guard
from tests.support import eko203_images as images


def test_k04_the_guard_scans_every_eko204_evidence_png() -> None:
    directory = guard.EVIDENCE_EKO204
    committed = sorted(directory.glob("*.png")) if directory.is_dir() else []
    assert guard.eko204_evidence_images() == committed
    for path in committed:
        assert images.qr_finder_triples(path.read_bytes()) == [], path.name


def test_k04_a_planted_qr_image_in_the_eko204_evidence_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    planted = tmp_path / "planted-qr.png"
    planted.write_bytes(images.encode_grey_png(guard.finder_grid()))
    monkeypatch.setattr(guard, "EVIDENCE_EKO204", tmp_path)
    assert guard.eko204_evidence_images() == [planted]
    with pytest.raises(AssertionError):
        guard.test_k06_no_committed_eko204_evidence_image_shows_a_qr_code(planted.name)


def test_k04_an_empty_eko204_directory_passes_only_when_nothing_is_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(guard, "EVIDENCE_EKO204", tmp_path)
    guard.test_k06_no_committed_eko204_evidence_image_shows_a_qr_code("<none>")
    (tmp_path / "x.png").write_bytes(images.encode_grey_png([bytes([255] * 8)] * 8))
    with pytest.raises(AssertionError):
        guard.test_k06_no_committed_eko204_evidence_image_shows_a_qr_code("<none>")
