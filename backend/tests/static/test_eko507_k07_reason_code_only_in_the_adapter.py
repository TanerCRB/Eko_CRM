"""EKO-5-07 K-07 (ADR-0006 addendum of 2026-12-04, section 1 / ADR-0006-C28; the EKO-5-07
addendum draft, section 2, ADR-0006-C39): Google's reason code `accessNotConfigured` appears
nowhere under `backend/app/` outside the Google adapter's package, comments included.

The EKO-5-01 static carrier checks hosts, the scope, field names and imports, but no reason code.
The whole of `backend/app/` is read, every file. The scan must also see the code inside the
adapter, where the classification lives: a scan that never finds it would pass for nothing.
"""

import pytest

from tests.support.repo import REPO_ROOT

APP = "backend/app/"
ADAPTER_DIR = "backend/app/integrations/google/"
REASON = "accessNotConfigured"


def app_files() -> dict[str, str]:
    """Every file under `backend/app/`, compiled caches excluded."""
    root = REPO_ROOT / APP
    files = {}
    for file in sorted(root.rglob("*")):
        if not file.is_file() or "__pycache__" in file.parts:
            continue
        files[file.relative_to(REPO_ROOT).as_posix()] = file.read_text(encoding="utf-8")
    return files


def outside_the_adapter(files: dict[str, str]) -> list[str]:
    found = []
    for path, source in sorted(files.items()):
        if path.startswith(ADAPTER_DIR):
            continue
        for number, line in enumerate(source.splitlines(), start=1):
            if REASON in line:
                found.append(f"{path}:{number}")
    return found


def test_eko507_k07_the_reason_code_is_named_only_in_the_adapter() -> None:
    files = app_files()
    assert "backend/app/services/calendar_sync.py" in files
    assert outside_the_adapter(files) == []
    assert any(REASON in source for path, source in files.items() if path.startswith(ADAPTER_DIR))


PLANTED = 'R = "accessNotConfigured"\n'


@pytest.mark.parametrize(
    "where",
    [
        "backend/app/services/calendar_sync.py",
        "backend/app/integrations/calendar.py",
        "backend/app/services/notes.txt",
    ],
)
def test_eko507_k07_a_planted_reason_code_outside_the_adapter_fails(where: str) -> None:
    assert outside_the_adapter({where: PLANTED}) == [f"{where}:1"]


def test_eko507_k07_contrast_a_comment_outside_the_adapter_fails_too() -> None:
    where = "backend/app/services/calendar_sync.py"
    assert outside_the_adapter({where: "x = 1\n# retried on accessNotConfigured\n"}) == [
        f"{where}:2"
    ]


def test_eko507_k07_contrast_the_same_line_inside_the_adapter_passes() -> None:
    assert outside_the_adapter({f"{ADAPTER_DIR}provider.py": PLANTED}) == []
