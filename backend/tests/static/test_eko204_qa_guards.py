"""EKO-2-04 QA: the K-04 QR-guard extension reads `docs/evidence/EKO-2-04/` itself.

The developer's tests of the extension read and patch the guard's own `EVIDENCE_EKO204`, so a
guard pointed at another directory (mutation EKO-2-04-K04-G2: `EVIDENCE_EKO204 = EVIDENCE`,
the EKO-2-03 directory) passed all of them: an image committed under EKO-2-04 would then never
be scanned. This test lists the EKO-2-04 evidence directory independently of the guard and
requires the guard to scan exactly those images; with the guard pointed elsewhere it names
what goes unscanned and what is scanned instead.
"""

from pathlib import Path

from tests.static import test_eko203_k06_evidence_images as guard
from tests.support.repo import REPO_ROOT

EKO204_EVIDENCE = REPO_ROOT / "docs" / "evidence" / "EKO-2-04"


def images_on_disk(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in guard.IMAGE_SUFFIXES
    )


def test_qa_k04_the_guard_scans_exactly_the_images_under_the_eko204_evidence() -> None:
    scan = getattr(guard, "eko204_evidence_images", None)
    assert callable(scan), "the QR guard has no EKO-2-04 extension"
    scanned = [path.resolve() for path in scan()]
    on_disk = [path.resolve() for path in images_on_disk(EKO204_EVIDENCE)]
    unscanned = [path.name for path in on_disk if path not in scanned]
    elsewhere = [str(path) for path in scanned if path not in on_disk]
    assert (unscanned, elsewhere) == ([], []), "the QR guard does not read the EKO-2-04 evidence"


def test_qa_k04_contrast_an_image_in_another_directory_is_not_an_eko204_image(
    tmp_path: Path,
) -> None:
    """The listing above does see images: one planted outside the EKO-2-04 directory is found
    in its own directory and is not one of the EKO-2-04 images."""
    planted = tmp_path / "planted.png"
    planted.write_bytes(b"\x89PNG\r\n\x1a\n")
    assert images_on_disk(tmp_path) == [planted]
    assert planted.resolve() not in [path.resolve() for path in images_on_disk(EKO204_EVIDENCE)]
